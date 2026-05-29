from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import duckdb
import pandas as pd

from .chunk_reporting import write_chunk_report
from .chunking import build_content_chunks, build_table_chunks
from .cross_validator import FinancialCrossValidator
from .facts import RESEARCH_WHITELIST_METRICS, build_financial_facts
from .industry_resolver import IndustryResolver
from .facts_reporting import write_facts_report
from .research_reporting import write_research_view_report
from .schema import DocumentRecord, EvidenceBlockRecord, TableEvidenceRecord
from .parser import build_document_record, build_evidence_blocks, build_table_evidence, discover_markdown_sources
from .reporting import write_validation_report
from .validation import write_test_report
from .utils import json_dumps


@dataclass
class IngestResult:
    documents: int
    evidence_blocks: int
    table_evidence: int
    content_chunks: int
    table_chunks: int
    financial_facts: int
    skipped: int


DDL = """
create or replace table documents as
select * from documents_df;

create or replace table evidence_blocks as
select * from evidence_blocks_df;

create or replace table table_evidence as
select * from table_evidence_df;

create or replace table content_chunks as
select * from content_chunks_df;

create or replace table table_chunks as
select * from table_chunks_df;

create or replace table financial_facts as
select * from financial_facts_df;

create or replace view financial_facts_primary as
select *
from financial_facts
where
  page_no is not null
  and value_kind = 'absolute'
  and confidence >= 0.9
  and needs_review = false;

create or replace view facts_for_research_v1 as
select * exclude(rn)
from (
  select *,
    row_number() over (
      partition by company_name_canonical, metric_name_canonical, period_label_canonical
      order by confidence desc, fact_id
    ) as rn
  from financial_facts_primary
  where
    company_name_canonical is not null
    and metric_name_canonical in ({research_metric_list})
) t
where rn = 1;

create or replace view document_overview as
select
  d.*,
  coalesce(b.block_count, 0) as evidence_block_count,
  coalesce(t.table_count, 0) as table_evidence_count,
  coalesce(c.content_chunk_count, 0) as content_chunk_count,
  coalesce(tc.table_chunk_count, 0) as table_chunk_count,
  coalesce(f.fact_count, 0) as financial_fact_count
from documents d
left join (
  select doc_id, count(*) as block_count
  from evidence_blocks
  group by doc_id
) b using (doc_id)
left join (
  select doc_id, count(*) as table_count
  from table_evidence
  group by doc_id
) t using (doc_id)
left join (
  select doc_id, count(*) as content_chunk_count
  from content_chunks
  group by doc_id
) c using (doc_id)
left join (
  select doc_id, count(*) as table_chunk_count
  from table_chunks
  group by doc_id
) tc using (doc_id)
left join (
  select doc_id, count(*) as fact_count
  from financial_facts
  group by doc_id
) f using (doc_id)
left join (
  select doc_id, count(*) as primary_fact_count
  from financial_facts_primary
  group by doc_id
) fp using (doc_id);
"""


def ingest_roots(roots: Iterable[Path], output_dir: Path) -> IngestResult:
    output_dir.mkdir(parents=True, exist_ok=True)
    documents: list[dict] = []
    evidence_blocks: list[dict] = []
    table_evidence: list[dict] = []
    markdown_by_doc: dict[str, str] = {}
    skipped = 0

    for root in roots:
        for source_kind, md_path in discover_markdown_sources(root):
            try:
                doc, parsed, content_list, table_index = build_document_record(source_kind, md_path)
            except Exception:
                skipped += 1
                continue
            documents.append(doc.model_dump())
            markdown_by_doc[doc.doc_id] = parsed.text
            evidence_blocks.extend(record.model_dump() for record in build_evidence_blocks(doc, parsed, content_list))
            table_evidence.extend(record.model_dump() for record in build_table_evidence(doc, parsed, table_index))

    doc_models = [DocumentRecord(**item) for item in documents]
    block_models = [EvidenceBlockRecord(**item) for item in evidence_blocks]
    table_models = [TableEvidenceRecord(**item) for item in table_evidence]
    content_chunks = [record.model_dump() for record in build_content_chunks(doc_models, block_models)]
    table_chunks = [record.model_dump() for record in build_table_chunks(doc_models, table_models, markdown_by_doc)]
    from .schema import TableChunkRecord
    table_chunk_models = [TableChunkRecord(**item) for item in table_chunks]
    industry_resolver = IndustryResolver(cache_path=output_dir / "industry_cache.duckdb")
    try:
        financial_facts = [record.model_dump() for record in build_financial_facts(doc_models, table_chunk_models, industry_resolver=industry_resolver)]
    finally:
        industry_resolver.close()

    docs_df = pd.DataFrame(documents)
    blocks_df = pd.DataFrame(evidence_blocks)
    tables_df = pd.DataFrame(table_evidence)
    content_chunks_df = pd.DataFrame(content_chunks)
    table_chunks_df = pd.DataFrame(table_chunks)
    financial_facts_df = pd.DataFrame(financial_facts)

    db_path = output_dir / "evidence.duckdb"
    con = duckdb.connect(str(db_path))
    con.register("documents_df", docs_df)
    con.register("evidence_blocks_df", blocks_df)
    con.register("table_evidence_df", tables_df)
    con.register("content_chunks_df", content_chunks_df)
    con.register("table_chunks_df", table_chunks_df)
    con.register("financial_facts_df", financial_facts_df)
    research_metric_list = ", ".join("'" + metric + "'" for metric in sorted(RESEARCH_WHITELIST_METRICS))
    con.execute(DDL.format(research_metric_list=research_metric_list))
    con.execute(f"COPY documents TO '{(output_dir / 'documents.parquet').as_posix()}' (FORMAT PARQUET)")
    con.execute(
        f"COPY evidence_blocks TO '{(output_dir / 'evidence_blocks.parquet').as_posix()}' (FORMAT PARQUET)"
    )
    con.execute(
        f"COPY table_evidence TO '{(output_dir / 'table_evidence.parquet').as_posix()}' (FORMAT PARQUET)"
    )
    con.execute(
        f"COPY content_chunks TO '{(output_dir / 'content_chunks.parquet').as_posix()}' (FORMAT PARQUET)"
    )
    con.execute(
        f"COPY table_chunks TO '{(output_dir / 'table_chunks.parquet').as_posix()}' (FORMAT PARQUET)"
    )
    con.execute(
        f"COPY financial_facts TO '{(output_dir / 'financial_facts.parquet').as_posix()}' (FORMAT PARQUET)"
    )

    summary = {
        "roots": [str(root) for root in roots],
        "documents": len(documents),
        "evidence_blocks": len(evidence_blocks),
        "table_evidence": len(table_evidence),
        "content_chunks": len(content_chunks),
        "table_chunks": len(table_chunks),
        "financial_facts": len(financial_facts),
        "skipped": skipped,
    }
    (output_dir / "run_summary.json").write_text(json_dumps(summary), encoding="utf-8")
    con.close()
    # 勾稽关系校验
    validator = FinancialCrossValidator(db_path)
    validation_result = validator.validate()
    print(
        f"cross_validation: checked={validation_result.facts_checked} "
        f"anomalies={validation_result.anomalies_found}"
    )
    write_validation_report(db_path, output_dir)
    write_test_report(db_path, output_dir)
    write_chunk_report(db_path, output_dir)
    write_facts_report(db_path, output_dir)
    write_research_view_report(db_path, output_dir)
    return IngestResult(
        documents=len(documents),
        evidence_blocks=len(evidence_blocks),
        table_evidence=len(table_evidence),
        content_chunks=len(content_chunks),
        table_chunks=len(table_chunks),
        financial_facts=len(financial_facts),
        skipped=skipped,
    )
