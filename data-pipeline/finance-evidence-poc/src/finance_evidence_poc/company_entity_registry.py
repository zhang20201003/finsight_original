from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

import duckdb
import pandas as pd

from .schema import CompanyAliasRecord, CompanyEntityRecord
from .utils import PAGE_TAG_RE, clean_text, json_dumps, sha256_text


LEGAL_NAME_RE = re.compile(
    r"([\u4e00-\u9fffA-Za-z0-9·（）()\-]{2,60}?(?:集团股份有限公司|银行股份有限公司|证券股份有限公司|保险股份有限公司|股份有限公司|有限责任公司|有限公司))"
)
COMPANY_NAME_FIELD_RE = re.compile(
    r"公司的中文名称\s*([\u4e00-\u9fffA-Za-z0-9·（）()\-]{2,60}?(?:集团股份有限公司|银行股份有限公司|证券股份有限公司|保险股份有限公司|股份有限公司|有限责任公司|有限公司))"
)
GLOSSARY_COMPANY_RE = re.compile(
    r"(?:“?公司”?、?“?本公司”?|公司、本公司)\s*指\s*([\u4e00-\u9fffA-Za-z0-9·（）()\-]{2,60}?(?:集团股份有限公司|银行股份有限公司|证券股份有限公司|保险股份有限公司|股份有限公司|有限责任公司|有限公司))"
)


@dataclass
class CompanyRegistryBuildResult:
    entities: int
    aliases: int


def _display_name(name: str) -> str:
    cleaned = clean_text(name)
    replacements = [
        ("股份有限公司", ""),
        ("有限责任公司", ""),
        ("有限公司", ""),
    ]
    for raw, target in replacements:
        if cleaned.endswith(raw):
            cleaned = cleaned[: -len(raw)] + target
            break
    return cleaned.strip() or name


def _entity_stem(name: str | None) -> str:
    cleaned = clean_text(name or "")
    replacements = [
        "集团股份有限公司",
        "银行股份有限公司",
        "证券股份有限公司",
        "保险股份有限公司",
        "股份有限公司",
        "有限责任公司",
        "有限公司",
    ]
    for suffix in replacements:
        if cleaned.endswith(suffix):
            cleaned = cleaned[: -len(suffix)]
            break
    for prefix in ["本行", "本公司", "本集团", "公司指", "指"]:
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix) :]
    return cleaned.strip()


def _candidate_matches_anchor(candidate: str, anchors: list[str]) -> bool:
    candidate_stem = _entity_stem(candidate)
    if not candidate_stem:
        return False
    for anchor in anchors:
        anchor_stem = _entity_stem(anchor)
        if not anchor_stem:
            continue
        if anchor_stem in candidate or candidate_stem in anchor:
            return True
        if anchor_stem in candidate_stem or candidate_stem in anchor_stem:
            return True
    return False


def _looks_like_full_legal_name(name: str | None) -> bool:
    if not name:
        return False
    return bool(LEGAL_NAME_RE.fullmatch(clean_text(name)))


def _extract_legal_name_from_markdown(md_path: Path, anchors: list[str]) -> tuple[str | None, list[dict[str, object]]]:
    if not md_path.exists():
        return None, []
    lines = md_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    current_page: int | None = None
    candidates: list[tuple[int, int, str]] = []
    evidence_refs: list[dict[str, object]] = []
    for idx, raw_line in enumerate(lines[:220], start=1):
        stripped = raw_line.strip()
        tag = PAGE_TAG_RE.match(stripped)
        if tag:
            current_page = int(tag.group(1))
            continue
        line = clean_text(stripped)
        if not line:
            continue
        strong_candidates: list[tuple[int, int, str]] = []
        field_match = COMPANY_NAME_FIELD_RE.search(line)
        if field_match:
            strong_candidates.append((24, idx, field_match.group(1).strip()))
        glossary_match = GLOSSARY_COMPANY_RE.search(line)
        if glossary_match:
            strong_candidates.append((22, idx, glossary_match.group(1).strip()))
        for score, line_no, legal in strong_candidates:
            if not _candidate_matches_anchor(legal, anchors):
                continue
            candidates.append((score, line_no, legal))
            evidence_refs.append(
                {
                    "page_no": current_page,
                    "line_no": line_no,
                    "excerpt": line[:160],
                }
            )
        for match in LEGAL_NAME_RE.finditer(line):
            legal = match.group(1).strip()
            for prefix in ["指", "本行", "本公司", "本集团"]:
                if legal.startswith(prefix):
                    legal = legal[len(prefix) :].strip()
            if not _candidate_matches_anchor(legal, anchors):
                continue
            score = 10
            if idx <= 20:
                score += 4
            if current_page in {1, 2, 3}:
                score += 3
            if "公司" in line and ("中文名称" in line or "本行" in line or "本公司" in line):
                score += 2
            candidates.append((score, idx, legal))
            evidence_refs.append(
                {
                    "page_no": current_page,
                    "line_no": idx,
                    "excerpt": line[:160],
                }
            )
    if not candidates:
        return None, []
    candidates.sort(key=lambda item: (-item[0], len(item[2]), item[1]))
    return candidates[0][2], evidence_refs[:8]


def build_company_entity_registry(duckdb_path: Path, output_dir: Path) -> CompanyRegistryBuildResult:
    output_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(duckdb_path), read_only=True)
    rows = con.execute(
        """
        select
          d.doc_id,
          coalesce(d.company_name, '') as document_company_name,
          coalesce(max(f.company_name_canonical), '') as fact_company_canonical,
          coalesce(d.source_md_path, '') as source_md_path,
          coalesce(cast(d.report_year as varchar), '') as report_year
        from documents d
        left join financial_facts f on d.doc_id = f.doc_id
        group by 1, 2, 4, 5
        order by d.doc_id
        """
    ).fetchall()
    con.close()

    grouped: dict[str, dict[str, object]] = {}

    for doc_id, document_company_name, fact_company_canonical, source_md_path, report_year in rows:
        source_path = Path(source_md_path) if source_md_path else None
        anchor_names = [name for name in [fact_company_canonical, document_company_name] if name]
        legal_name, legal_refs = _extract_legal_name_from_markdown(source_path, anchor_names) if source_path else (None, [])
        canonical_name = fact_company_canonical or document_company_name or legal_name
        if not canonical_name:
            continue
        company_id = "co:" + sha256_text(canonical_name)[:16]
        bucket = grouped.setdefault(
            company_id,
            {
                "company_id": company_id,
                "canonical_name": canonical_name,
                "display_name": _display_name(canonical_name),
                "legal_name": legal_name or None,
                "aliases": {},
                "source_docs": set(),
                "source_paths": set(),
                "report_years": set(),
                "evidence_refs": [],
            },
        )

        if legal_name and not bucket.get("legal_name"):
            bucket["legal_name"] = legal_name
        bucket["source_docs"].add(doc_id)
        if source_md_path:
            bucket["source_paths"].add(source_md_path)
        if report_year:
            bucket["report_years"].add(report_year)

        alias_map: dict[str, dict[str, object]] = bucket["aliases"]  # type: ignore[assignment]
        candidates = [
            (document_company_name, "document_name", 0.88),
            (fact_company_canonical, "fact_canonical", 0.92),
            (legal_name, "legal_name", 0.98),
            (_display_name(canonical_name), "display_name", 0.86),
        ]
        for alias, alias_type, confidence in candidates:
            alias = clean_text(alias or "")
            if not alias:
                continue
            slot = alias_map.setdefault(
                alias,
                {
                    "alias": alias,
                    "alias_type": alias_type,
                    "source_docs": set(),
                    "evidence_refs": [],
                    "confidence": confidence,
                },
            )
            slot["source_docs"].add(doc_id)
            if alias_type == "legal_name":
                slot["confidence"] = max(float(slot["confidence"]), confidence)
            if legal_refs and alias == legal_name:
                slot["evidence_refs"].extend(legal_refs[:2])

        bucket["evidence_refs"].extend(legal_refs[:3])

    entity_records: list[CompanyEntityRecord] = []
    alias_records: list[CompanyAliasRecord] = []
    for payload in grouped.values():
        aliases = payload["aliases"]
        alias_list = sorted(aliases)
        source_docs = sorted(payload["source_docs"])
        source_paths = sorted(payload["source_paths"])
        report_years = sorted(payload["report_years"])
        evidence_refs = payload["evidence_refs"][:12]
        legal_name = payload["legal_name"]
        canonical_name = payload["canonical_name"]
        if not legal_name:
            review_status = "needs_review"
            confidence = 0.88
            notes = "Canonical entity is anchored to the current fact/document name; no legal-name evidence was found in the early markdown window."
        elif _looks_like_full_legal_name(canonical_name) and canonical_name != legal_name:
            review_status = "needs_review"
            confidence = 0.90
            notes = f"Canonical entity `{canonical_name}` and extracted legal name `{legal_name}` are both full-form entities but differ; review whether this is a parent/subsidiary alias."
        else:
            review_status = "reviewed"
            confidence = 0.98
            notes = None
        entity_records.append(
            CompanyEntityRecord(
                company_id=payload["company_id"],
                canonical_name=canonical_name,
                display_name=payload["display_name"],
                legal_name=legal_name,
                alias_count=len(alias_list),
                aliases_json=json_dumps(alias_list),
                source_doc_count=len(source_docs),
                source_docs_json=json_dumps(source_docs),
                source_paths_json=json_dumps(source_paths),
                evidence_refs_json=json_dumps(evidence_refs),
                report_years_json=json_dumps(report_years),
                review_status=review_status,
                confidence=confidence,
                notes=notes,
            )
        )
        for alias in alias_list:
            alias_payload = aliases[alias]
            alias_records.append(
                CompanyAliasRecord(
                    company_id=payload["company_id"],
                    alias=alias,
                    alias_type=str(alias_payload["alias_type"]),
                    source_doc_count=len(alias_payload["source_docs"]),
                    source_docs_json=json_dumps(sorted(alias_payload["source_docs"])),
                    evidence_refs_json=json_dumps(alias_payload["evidence_refs"][:4]),
                    confidence=float(alias_payload["confidence"]),
                )
            )

    entity_df = pd.DataFrame([record.model_dump() for record in entity_records])
    alias_df = pd.DataFrame([record.model_dump() for record in alias_records])

    registry_db = output_dir / "company_entity_registry.duckdb"
    if registry_db.exists():
        registry_db.unlink()
    out = duckdb.connect(str(registry_db))
    out.register("company_entities_df", entity_df)
    out.register("company_aliases_df", alias_df)
    out.execute("create table company_entities as select * from company_entities_df")
    out.execute("create table company_aliases as select * from company_aliases_df")
    out.execute(
        f"COPY company_entities TO '{(output_dir / 'company_entities.parquet').as_posix()}' (FORMAT PARQUET)"
    )
    out.execute(
        f"COPY company_aliases TO '{(output_dir / 'company_aliases.parquet').as_posix()}' (FORMAT PARQUET)"
    )
    out.close()

    lines = [
        "# Company Entity Registry Report",
        "",
        "This registry is a sidecar entity layer for company canonical names, aliases, and provenance.",
        "",
        f"- entities: {len(entity_records)}",
        f"- aliases: {len(alias_records)}",
        "",
        "## Entity Summary",
        "",
        "| company_id | canonical_name | display_name | legal_name | alias_count | source_docs | review_status | confidence |",
        "|---|---|---|---|---:|---:|---|---:|",
    ]
    for row in entity_records:
        lines.append(
            f"| {row.company_id} | {row.canonical_name} | {row.display_name} | {row.legal_name or ''} | {row.alias_count} | {row.source_doc_count} | {row.review_status} | {row.confidence:.2f} |"
        )
    lines.extend(
        [
            "",
            "## Alias Summary",
            "",
            "| company_id | alias | alias_type | source_docs | confidence |",
            "|---|---|---|---:|---:|",
        ]
    )
    for row in alias_records[:120]:
        lines.append(
            f"| {row.company_id} | {row.alias} | {row.alias_type} | {row.source_doc_count} | {row.confidence:.2f} |"
        )
    review_rows = [row for row in entity_records if row.review_status != "reviewed"]
    lines.extend(
        [
            "",
            "## Review Queue",
            "",
            "| company_id | canonical_name | legal_name | notes |",
            "|---|---|---|---|",
        ]
    )
    for row in review_rows:
        note = (row.notes or "").replace("|", "\\|")
        lines.append(f"| {row.company_id} | {row.canonical_name} | {row.legal_name or ''} | {note} |")
    (output_dir / "company_entity_registry_report.md").write_text("\n".join(lines), encoding="utf-8")

    review_lines = [
        "# Company Entity Review Queue",
        "",
        "These entities need follow-up before they should be treated as fully stable registry anchors.",
        "",
        f"- total_review_items: {len(review_rows)}",
        "",
        "| canonical_name | display_name | legal_name | source_docs | suggested_action | notes |",
        "|---|---|---|---:|---|---|",
    ]
    for row in review_rows:
        if not row.legal_name:
            action = "find legal-name evidence from early markdown/company-info table"
        else:
            action = "confirm whether canonical_name and legal_name are parent/subsidiary or acceptable alias forms"
        note = (row.notes or "").replace("|", "\\|")
        review_lines.append(
            f"| {row.canonical_name} | {row.display_name} | {row.legal_name or ''} | {row.source_doc_count} | {action} | {note} |"
        )
    (output_dir / "company_entity_review_queue.md").write_text("\n".join(review_lines), encoding="utf-8")

    return CompanyRegistryBuildResult(
        entities=len(entity_records),
        aliases=len(alias_records),
    )
