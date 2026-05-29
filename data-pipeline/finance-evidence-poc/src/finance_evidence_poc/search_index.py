from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json

import duckdb
import sqlite3


@dataclass
class SearchIndexResult:
    documents: int
    chunk_docs: int
    fact_docs: int


def _entity_title(canonical_name: str, display_name: str, legal_name: str) -> str:
    return legal_name or canonical_name or display_name


def _load_registry(registry_path: Path | None) -> tuple[dict[str, dict[str, str]], dict[str, dict[str, str]]]:
    if not registry_path or not registry_path.exists():
        return {}, {}
    con = duckdb.connect(str(registry_path), read_only=True)
    doc_to_names: dict[str, tuple[str, str]] = {}
    alias_to_names: dict[str, tuple[str, str]] = {}
    entity_rows = con.execute(
        """
        select canonical_name, display_name, coalesce(legal_name, ''), aliases_json, source_docs_json
        from company_entities
        """
    ).fetchall()
    con.close()
    doc_to_names_dict: dict[str, dict[str, str]] = {}
    alias_to_names_dict: dict[str, dict[str, str]] = {}
    for canonical_name, display_name, legal_name, aliases_json, source_docs_json in entity_rows:
        payload = {
            "canonical_name": canonical_name,
            "display_name": display_name,
            "legal_name": legal_name,
        }
        for doc_id in json.loads(source_docs_json or "[]"):
            doc_to_names_dict[str(doc_id)] = payload
        for alias in json.loads(aliases_json or "[]"):
            alias_to_names_dict[str(alias)] = payload
        alias_to_names_dict[str(canonical_name)] = payload
        alias_to_names_dict[str(display_name)] = payload
        if legal_name:
            alias_to_names_dict[str(legal_name)] = payload
    return doc_to_names_dict, alias_to_names_dict


def build_search_index(duckdb_path: Path, sqlite_path: Path, registry_path: Path | None = None) -> SearchIndexResult:
    sqlite_path.parent.mkdir(parents=True, exist_ok=True)
    if sqlite_path.exists():
        sqlite_path.unlink()

    doc_to_names, alias_to_names = _load_registry(registry_path)
    con = duckdb.connect(str(duckdb_path), read_only=True)
    docs = con.execute(
        """
        select
          doc_id,
          coalesce(company_name, '') as company_name,
          coalesce(cast(report_year as varchar), '') as report_year,
          coalesce(report_type, '') as report_type,
          coalesce(source_md_path, '') as source_md_path
        from documents
        """
    ).fetchall()
    chunk_rows = con.execute(
        """
        select
          chunk_id as record_id,
          doc_id,
          'content_chunk' as record_type,
          coalesce(cast(page_no as varchar), '') as page_no,
          coalesce(heading_path, '') as heading_path,
          coalesce(semantic_role, '') as semantic_role,
          coalesce(text_content, '') as body
        from content_chunks
        where is_searchable = true
        union all
        select
          table_chunk_id as record_id,
          doc_id,
          'table_chunk' as record_type,
          coalesce(cast(page_no as varchar), '') as page_no,
          coalesce(heading_path, '') as heading_path,
          coalesce(semantic_role, '') as semantic_role,
          coalesce(table_text, '') as body
        from table_chunks
        where is_searchable = true
        """
    ).fetchall()
    fact_rows = con.execute(
        """
        select
          fact_id as record_id,
          doc_id,
          'research_fact' as record_type,
          coalesce(cast(page_no as varchar), '') as page_no,
          coalesce(metric_name_canonical, '') as heading_path,
          'financial_fact' as semantic_role,
          coalesce(company_name_canonical, '') as company_name_canonical,
          coalesce(metric_name_canonical, '') as metric_name_canonical,
          coalesce(period_label, '') as period_label,
          coalesce(value_raw, '') as value_raw,
          coalesce(unit, '') as unit,
          coalesce(currency, '') as currency
        from facts_for_research_v1
        """
    ).fetchall()
    con.close()

    normalized_docs = []
    for doc_id, company_name, report_year, report_type, source_md_path in docs:
        entity = doc_to_names.get(doc_id, alias_to_names.get(company_name, {"canonical_name": company_name, "display_name": company_name, "legal_name": ""}))
        normalized_docs.append((doc_id, _entity_title(entity["canonical_name"], entity["display_name"], entity["legal_name"]), report_year, report_type, source_md_path))

    normalized_fact_rows = []
    for record_id, doc_id, record_type, page_no, heading_path, semantic_role, company_name_canonical, metric_name_canonical, period_label, value_raw, unit, currency in fact_rows:
        entity = doc_to_names.get(doc_id, alias_to_names.get(company_name_canonical, {"canonical_name": company_name_canonical, "display_name": company_name_canonical, "legal_name": ""}))
        title_name = _entity_title(entity["canonical_name"], entity["display_name"], entity["legal_name"])
        company_tokens = [title_name]
        if entity["display_name"] and entity["display_name"] != title_name:
            company_tokens.append(entity["display_name"])
        body = " ".join(
            token
            for token in [
                *company_tokens,
                metric_name_canonical,
                period_label,
                value_raw,
                unit,
                currency,
            ]
            if token
        ).strip()
        normalized_fact_rows.append((record_id, doc_id, record_type, page_no, heading_path, semantic_role, body))

    sql = sqlite3.connect(str(sqlite_path))
    sql.execute("pragma journal_mode = wal;")
    sql.execute(
        """
        create table documents (
          doc_id text primary key,
          company_name text,
          report_year text,
          report_type text,
          source_md_path text
        )
        """
    )
    sql.executemany(
        "insert into documents (doc_id, company_name, report_year, report_type, source_md_path) values (?, ?, ?, ?, ?)",
        normalized_docs,
    )
    sql.execute(
        """
        create virtual table search_records using fts5(
          record_id unindexed,
          doc_id unindexed,
          record_type unindexed,
          page_no unindexed,
          heading_path,
          semantic_role,
          body
        )
        """
    )
    sql.executemany(
        "insert into search_records (record_id, doc_id, record_type, page_no, heading_path, semantic_role, body) values (?, ?, ?, ?, ?, ?, ?)",
        chunk_rows + normalized_fact_rows,
    )
    sql.commit()
    sql.close()

    return SearchIndexResult(
        documents=len(docs),
        chunk_docs=len(chunk_rows),
        fact_docs=len(fact_rows),
    )
