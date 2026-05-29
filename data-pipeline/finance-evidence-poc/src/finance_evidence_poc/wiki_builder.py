from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json
import re

import duckdb


def slugify(text: str) -> str:
    text = text.strip().lower()
    text = text.replace("/", "-").replace("\\", "-")
    text = re.sub(r"\s+", "-", text)
    text = re.sub(r"[^0-9a-z\u4e00-\u9fff\-]+", "", text)
    text = re.sub(r"-{2,}", "-", text).strip("-")
    return text or "untitled"


def _frontmatter(title: str, page_type: str, tags: list[str], sources: list[str]) -> str:
    tags_yaml = "[" + ", ".join(tags) + "]"
    sources_yaml = "[" + ", ".join(sources) + "]"
    return "\n".join(
        [
            "---",
            f"title: {title}",
            "created: 2026-04-26",
            "updated: 2026-04-26",
            f"type: {page_type}",
            f"tags: {tags_yaml}",
            f"sources: {sources_yaml}",
            "confidence: medium",
            "---",
            "",
        ]
    )


def _entity_title(entity: dict[str, str], fallback: str) -> str:
    return entity.get("legal_name") or entity.get("canonical_name") or fallback


@dataclass
class WikiBuildResult:
    company_pages: int
    metric_pages: int
    raw_pages: int
    query_pages: int


def _load_registry(registry_path: Path | None) -> tuple[dict[str, dict[str, str]], dict[str, dict[str, str]]]:
    if not registry_path or not registry_path.exists():
        return {}, {}
    con = duckdb.connect(str(registry_path), read_only=True)
    rows = con.execute(
        """
        select company_id, canonical_name, display_name, coalesce(legal_name, ''), aliases_json, source_docs_json
        from company_entities
        """
    ).fetchall()
    con.close()
    doc_map: dict[str, dict[str, str]] = {}
    alias_map: dict[str, dict[str, str]] = {}
    for company_id, canonical_name, display_name, legal_name, aliases_json, source_docs_json in rows:
        payload = {
            "company_id": company_id,
            "canonical_name": canonical_name,
            "display_name": display_name,
            "legal_name": legal_name,
        }
        for doc_id in json.loads(source_docs_json or "[]"):
            doc_map[str(doc_id)] = payload
        for alias in json.loads(aliases_json or "[]"):
            alias_map[str(alias)] = payload
        alias_map[str(canonical_name)] = payload
        alias_map[str(display_name)] = payload
    return doc_map, alias_map


def build_wiki(duckdb_path: Path, wiki_root: Path, registry_path: Path | None = None) -> WikiBuildResult:
    con = duckdb.connect(str(duckdb_path), read_only=True)
    doc_registry, alias_registry = _load_registry(registry_path)
    wiki_root.mkdir(parents=True, exist_ok=True)
    for rel in [
        "raw/documents",
        "entities/companies",
        "concepts/metrics",
        "comparisons",
        "queries",
    ]:
        (wiki_root / rel).mkdir(parents=True, exist_ok=True)
    for rel in [
        "raw/documents",
        "entities/companies",
        "concepts/metrics",
        "queries",
    ]:
        for path in (wiki_root / rel).glob("*.md"):
            path.unlink()

    schema_md = """# Wiki Schema

## Domain
Financial report evidence, normalized metrics, and research-ready fact views for listed companies.

## Conventions
- File names: lowercase slugs or Chinese names without spaces when safe.
- Use `[[wikilinks]]` to connect company pages, metric pages, and query pages.
- Raw sources are immutable references to normalized project outputs.
- Primary facts come from `facts_for_research_v1`; raw facts remain outside the wiki narrative.
- Every entity/concept page should include provenance bullets with document id and page number.

## Tag Taxonomy
- company
- metric
- research
- evidence
- financial-statement
- analytical-table
- narrative

## Page Thresholds
- Create company pages for all companies present in `facts_for_research_v1`
- Create metric pages only for canonical whitelist metrics
- Query pages should summarize reusable cross-company comparisons
"""
    (wiki_root / "SCHEMA.md").write_text(schema_md, encoding="utf-8")

    log_md = """# Wiki Log

## [2026-04-26] create | Wiki initialized
- Structure created from finance_evidence_poc
"""
    (wiki_root / "log.md").write_text(log_md, encoding="utf-8")

    doc_rows = con.execute(
        """
        select
          f.doc_id,
          coalesce(max(f.company_name_canonical), '(unknown)') as company_name_canonical,
          coalesce(max(cast(f.report_year as varchar)), '') as report_year,
          coalesce(max(f.report_type), '') as report_type,
          coalesce(max(d.source_md_path), '') as source_md_path,
          count(*) as fact_count
        from financial_facts_primary f
        left join documents d on f.doc_id = d.doc_id
        group by f.doc_id
        order by company_name_canonical, f.doc_id
        """
    ).fetchall()

    raw_pages = 0
    for doc_id, company, report_year, report_type, source_md_path, fact_count in doc_rows:
        entity = doc_registry.get(doc_id, alias_registry.get(company, {"canonical_name": company, "display_name": company, "legal_name": ""}))
        canonical_name = _entity_title(entity, company)
        display_name = entity["display_name"]
        legal_name = entity["legal_name"]
        slug = slugify(doc_id)
        title = f"{canonical_name} {report_year} {report_type}".strip()
        body = _frontmatter(
            title=title,
            page_type="summary",
            tags=["evidence", "financial-statement"],
            sources=[],
        )
        body += "\n".join(
            [
                "# Raw Document Record",
                "",
                f"- doc_id: `{doc_id}`",
                f"- company: {canonical_name}",
                f"- display_name: {display_name}",
                f"- legal_name: {legal_name}",
                f"- report_year: {report_year}",
                f"- report_type: {report_type}",
                f"- source_md_path: `{source_md_path}`",
                f"- primary_fact_count: {fact_count}",
                "",
            ]
        )
        (wiki_root / "raw/documents" / f"{slug}.md").write_text(body, encoding="utf-8")
        raw_pages += 1

    company_rows = con.execute(
        """
        select
          company_name_canonical,
          count(*) as fact_count,
          count(distinct metric_name_canonical) as metric_count
        from facts_for_research_v1
        group by 1
        order by company_name_canonical
        """
    ).fetchall()

    company_pages = 0
    company_index_lines: list[str] = []
    for company, fact_count, metric_count in company_rows:
        sample_rows = con.execute(
            """
            select metric_name_canonical, period_label_canonical, value_raw, coalesce(unit,''), coalesce(currency,''), doc_id, page_no
            from facts_for_research_v1
            where company_name_canonical = ?
            order by metric_name_canonical, period_label_canonical
            limit 30
            """,
            [company],
        ).fetchall()
        source_docs = sorted({row[5] for row in sample_rows})
        entity = None
        for doc_id in source_docs:
            if doc_id in doc_registry:
                entity = doc_registry[doc_id]
                break
        if entity is None:
            entity = alias_registry.get(company, {"canonical_name": company, "display_name": company, "legal_name": ""})
        page_title = _entity_title(entity, company)
        display_name = entity["display_name"]
        legal_name = entity["legal_name"]
        company_slug = slugify(page_title)
        sources = [f"raw/documents/{slugify(doc_id)}.md" for doc_id in source_docs]
        body = _frontmatter(
            title=page_title,
            page_type="entity",
            tags=["company", "research"],
            sources=sources,
        )
        body += "\n".join(
            [
                f"# {page_title}",
                "",
                f"- display_name: {display_name}",
                f"- legal_name: {legal_name}",
                f"- primary facts: {fact_count}",
                f"- canonical metrics covered: {metric_count}",
                f"- linked metric pages: {metric_count}",
                "",
                "## Sample Research Facts",
                "",
                "| metric | period | value | unit | currency | source |",
                "|---|---|---|---|---|---|",
            ]
        )
        for metric, period, value, unit, currency, doc_id, page_no in sample_rows:
            source_ref = f"[[raw/documents/{slugify(doc_id)}|{doc_id}]] p.{page_no}"
            body += f"\n| [[concepts/metrics/{slugify(metric)}|{metric}]] | {period} | {value} | {unit} | {currency} | {source_ref} |"
        body += "\n\n## Related Metrics\n\n"
        metric_links = sorted({f"[[concepts/metrics/{slugify(row[0])}|{row[0]}]]" for row in sample_rows})
        body += "- " + "\n- ".join(metric_links[:20]) + "\n"
        (wiki_root / "entities/companies" / f"{company_slug}.md").write_text(body, encoding="utf-8")
        company_pages += 1
        company_index_lines.append(f"- [[entities/companies/{company_slug}|{page_title}]] — {fact_count} facts / {metric_count} metrics")

    metric_rows = con.execute(
        """
        select
          metric_name_canonical,
          count(*) as fact_count,
          count(distinct company_name_canonical) as company_count
        from facts_for_research_v1
        group by 1
        order by metric_name_canonical
        """
    ).fetchall()

    metric_pages = 0
    metric_index_lines: list[str] = []
    for metric, fact_count, company_count in metric_rows:
        metric_slug = slugify(metric)
        sample_rows = con.execute(
            """
            select company_name_canonical, period_label_canonical, value_raw, coalesce(unit,''), coalesce(currency,''), page_no, doc_id
            from facts_for_research_v1
            where metric_name_canonical = ?
            order by company_name_canonical, period_label_canonical
            limit 40
            """,
            [metric],
        ).fetchall()
        source_docs = sorted({row[6] for row in sample_rows})
        sources = [f"raw/documents/{slugify(doc_id)}.md" for doc_id in source_docs]
        body = _frontmatter(
            title=metric,
            page_type="concept",
            tags=["metric", "research"],
            sources=sources,
        )
        body += "\n".join(
            [
                f"# {metric}",
                "",
                f"- primary facts: {fact_count}",
                f"- companies covered: {company_count}",
                "",
                "## Sample Values",
                "",
                "| company | period | value | unit | currency | source |",
                "|---|---|---|---|---|---|",
            ]
        )
        for company, period, value, unit, currency, page_no, doc_id in sample_rows:
            entity = alias_registry.get(company, {"canonical_name": company, "display_name": company, "legal_name": ""})
            page_company = _entity_title(entity, company)
            source_ref = f"[[raw/documents/{slugify(doc_id)}|{doc_id}]] p.{page_no}"
            body += f"\n| [[entities/companies/{slugify(page_company)}|{page_company}]] | {period} | {value} | {unit} | {currency} | {source_ref} |"
        body += "\n"
        (wiki_root / "concepts/metrics" / f"{metric_slug}.md").write_text(body, encoding="utf-8")
        metric_pages += 1
        metric_index_lines.append(f"- [[concepts/metrics/{metric_slug}|{metric}]] — {fact_count} facts / {company_count} companies")

    query_slug = "research-v1-baseline"
    query_body = _frontmatter(
        title="Research View Baseline",
        page_type="query",
        tags=["research", "evidence"],
        sources=[],
    )
    query_body += "\n".join(
        [
            "# Research View Baseline",
            "",
            "This query page summarizes the current research-ready dataset generated from `facts_for_research_v1`.",
            "",
            "## Companies",
            "",
        ]
    )
    query_body += "\n".join(company_index_lines)
    query_body += "\n\n## Metrics\n\n"
    query_body += "\n".join(metric_index_lines)
    (wiki_root / "queries" / f"{query_slug}.md").write_text(query_body, encoding="utf-8")

    index_lines = [
        "# Wiki Index",
        "",
        "> Content catalog generated from the finance_evidence_poc research-ready facts.",
        "> Last updated: 2026-04-26",
        "",
        "## Entities",
        "",
        *company_index_lines,
        "",
        "## Concepts",
        "",
        *metric_index_lines,
        "",
        "## Queries",
        "",
        f"- [[queries/{query_slug}|Research View Baseline]] — baseline cross-company research input",
        "",
    ]
    (wiki_root / "index.md").write_text("\n".join(index_lines), encoding="utf-8")
    con.close()

    return WikiBuildResult(
        company_pages=company_pages,
        metric_pages=metric_pages,
        raw_pages=raw_pages,
        query_pages=1,
    )
