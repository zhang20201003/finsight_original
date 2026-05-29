from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import duckdb


@dataclass
class CompanyEntityReviewResult:
    review_items: int


def _loads(value: str) -> list:
    if not value:
        return []
    try:
        return json.loads(value)
    except Exception:
        return []


def _suggest_resolution(canonical_name: str, display_name: str, legal_name: str, aliases: list[str]) -> tuple[str, str]:
    if legal_name and canonical_name != legal_name:
        return (
            "Keep the listed-company entity as canonical for the current fact pipeline, but register the legal-name variant as a related subordinate or scoped alias rather than auto-merging silently.",
            "Likely parent/listed-entity vs subsidiary/business-unit ambiguity. Needs an explicit merge policy.",
        )
    if not legal_name and canonical_name.endswith("集团"):
        return (
            "Search the company-info table or glossary section for a full legal name and add it as `legal_name` while keeping the short listed-name as `display_name`.",
            "Short group-style canonical name is acceptable for display, but weak for audit and filing-grade traceability.",
        )
    if not legal_name and canonical_name.endswith("股份有限公司"):
        return (
            "Keep the current canonical name, but collect an explicit legal-name evidence snippet from the report's company-info section before marking the entity fully reviewed.",
            "Canonical name looks correct, but the registry still lacks hard legal-name evidence from the markdown source.",
        )
    if display_name and display_name != canonical_name:
        return (
            "Retain the current canonical name and keep the short display name as an alias only.",
            "This looks like a standard full-name vs short-name distinction.",
        )
    return (
        "Review alias evidence and confirm the canonical/display/legal split manually.",
        "The current registry signals uncertainty and needs a manual confirmation pass.",
    )


def build_company_entity_review_details(registry_db_path: Path, output_dir: Path) -> CompanyEntityReviewResult:
    con = duckdb.connect(str(registry_db_path), read_only=True)
    entity_rows = con.execute(
        """
        select
          company_id,
          canonical_name,
          display_name,
          coalesce(legal_name, '') as legal_name,
          aliases_json,
          source_docs_json,
          evidence_refs_json,
          review_status,
          coalesce(notes, '') as notes
        from company_entities
        where review_status <> 'reviewed'
        order by canonical_name
        """
    ).fetchall()

    alias_map: dict[str, list[tuple[str, str, int, float]]] = {}
    for company_id, alias, alias_type, source_doc_count, confidence in con.execute(
        """
        select company_id, alias, alias_type, source_doc_count, confidence
        from company_aliases
        order by company_id, alias
        """
    ).fetchall():
        alias_map.setdefault(company_id, []).append((alias, alias_type, source_doc_count, confidence))
    con.close()

    lines: list[str] = []
    lines.append("# Company Entity Review Details")
    lines.append("")
    lines.append("This report expands the `needs_review` queue into per-entity review notes for later human confirmation or Hermes skill-assisted follow-up.")
    lines.append("")
    lines.append(f"- review_items: {len(entity_rows)}")
    lines.append("")

    for idx, row in enumerate(entity_rows, start=1):
        company_id, canonical_name, display_name, legal_name, aliases_json, source_docs_json, evidence_refs_json, review_status, notes = row
        aliases = _loads(aliases_json)
        source_docs = _loads(source_docs_json)
        evidence_refs = _loads(evidence_refs_json)
        alias_rows = alias_map.get(company_id, [])
        suggested_action, rationale = _suggest_resolution(canonical_name, display_name, legal_name, aliases)

        lines.append(f"## Review Item {idx}: {canonical_name}")
        lines.append("")
        lines.append(f"- company_id: `{company_id}`")
        lines.append(f"- review_status: `{review_status}`")
        lines.append(f"- canonical_name: {canonical_name}")
        lines.append(f"- display_name: {display_name}")
        lines.append(f"- legal_name: {legal_name or '(missing)' }")
        lines.append(f"- source_docs: {', '.join(f'`{doc}`' for doc in source_docs) if source_docs else '(none)'}")
        lines.append("")
        lines.append("### Suggested Action")
        lines.append("")
        lines.append(f"- {suggested_action}")
        lines.append(f"- Rationale: {rationale}")
        if notes:
            lines.append(f"- Existing note: {notes}")
        lines.append("")
        lines.append("### Alias Evidence")
        lines.append("")
        lines.append("| alias | alias_type | source_docs | confidence |")
        lines.append("|---|---|---:|---:|")
        for alias, alias_type, source_doc_count, confidence in alias_rows:
            lines.append(f"| {alias} | {alias_type} | {source_doc_count} | {confidence:.2f} |")
        lines.append("")
        lines.append("### Provenance Snippets")
        lines.append("")
        if evidence_refs:
            for ref in evidence_refs:
                page_no = ref.get("page_no")
                line_no = ref.get("line_no")
                excerpt = str(ref.get("excerpt") or "").replace("\n", " ")
                lines.append(f"- p.{page_no} line {line_no}: {excerpt}")
        else:
            lines.append("- No strong legal-name snippet captured yet.")
        lines.append("")

    output_path = output_dir / "company_entity_review_details.md"
    output_path.write_text("\n".join(lines), encoding="utf-8")
    return CompanyEntityReviewResult(review_items=len(entity_rows))
