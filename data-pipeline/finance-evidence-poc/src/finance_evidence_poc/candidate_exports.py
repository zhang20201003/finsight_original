from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import duckdb

from .core_exports import _build_cards, _load_registry, _write_jsonl
from .facts import RESEARCH_WHITELIST_METRICS
from .utils import json_dumps


EXTENDED_METRICS = (
    "利润总额",
    "负债总额",
    "流动比率",
    "速动比率",
    "资产负债率",
    "利息保障倍数",
    "现金利息保障倍数",
)

CORE_METRICS = (
    "营业收入",
    "归母净利润",
    "扣非归母净利润",
    "经营现金流净额",
    "总资产",
    "归母净资产",
    "基本每股收益",
    "稀释每股收益",
    "加权平均净资产收益率",
)


@dataclass
class CandidateExportResult:
    extended_rows: int
    long_tail_rows: int
    evidence_cards: int


def build_candidate_exports(duckdb_path: Path, output_dir: Path, registry_path: Path | None = None) -> CandidateExportResult:
    output_dir.mkdir(parents=True, exist_ok=True)
    evidence_cards_dir = output_dir / "evidence_cards"
    evidence_cards_dir.mkdir(parents=True, exist_ok=True)

    registry = _load_registry(registry_path)
    con = duckdb.connect(str(duckdb_path))

    extended_metrics_sql = ", ".join(f"'{metric}'" for metric in EXTENDED_METRICS)
    core_metrics_sql = ", ".join(f"'{metric}'" for metric in CORE_METRICS)
    research_metrics_sql = ", ".join(f"'{metric}'" for metric in sorted(RESEARCH_WHITELIST_METRICS))

    con.execute(
        f"""
        create or replace table extended_financial_metrics_candidate as
        with ranked as (
          select
            f.*,
            d.source_md_path,
            tc.table_text as table_preview,
            row_number() over (
              partition by f.company_name_canonical, f.metric_name_canonical, f.period_label_canonical
              order by
                case
                  when f.unit_canonical in ('CNY','CNY_THOUSAND','CNY_TEN_THOUSAND','CNY_MILLION','CNY_PER_SHARE','PERCENT') then 0
                  when f.unit_canonical = 'CNY_UNKNOWN_SCALE' then 1
                  else 2
                end,
                f.confidence desc,
                f.page_no asc,
                f.fact_id asc
            ) as rn
          from financial_facts_primary f
          left join documents d using (doc_id)
          left join table_chunks tc on f.table_chunk_id = tc.table_chunk_id
          where f.metric_name_canonical in ({extended_metrics_sql})
        )
        select
          fact_id,
          doc_id,
          company_name_canonical,
          report_year,
          report_type,
          metric_name_raw,
          metric_name_canonical,
          period_label,
          period_label_canonical,
          value_raw,
          value_numeric,
          value_normalized,
          unit,
          unit_canonical,
          currency,
          currency_canonical,
          page_no,
          heading_path,
          table_chunk_id,
          source_table_evidence_id,
          source_md_path,
          coalesce(table_preview, '') as table_preview,
          confidence,
          'pending' as review_status
        from ranked
        where rn = 1
        order by company_name_canonical, metric_name_canonical, period_label_canonical, fact_id
        """
    )

    con.execute(
        f"""
        create or replace table long_tail_metric_review_queue as
        with enriched as (
          select
            f.fact_id,
            f.doc_id,
            f.company_name_canonical,
            f.report_year,
            f.report_type,
            f.metric_name_raw,
            f.metric_name_canonical,
            f.period_label,
            f.period_label_canonical,
            f.value_raw,
            f.value_numeric,
            f.value_normalized,
            f.unit,
            f.unit_canonical,
            f.currency,
            f.currency_canonical,
            f.page_no,
            f.heading_path,
            f.table_chunk_id,
            f.source_table_evidence_id,
            d.source_md_path,
            tc.table_text as table_preview,
            f.confidence,
            case
              when f.metric_name_canonical is null then 'metric_alias'
              when f.metric_name_canonical not in ({core_metrics_sql}) and f.metric_name_canonical not in ({extended_metrics_sql}) then 'industry_specific'
              when f.unit_canonical = 'CNY_UNKNOWN_SCALE' then 'unit_unknown'
              when f.period_label_canonical in ('CURRENT_PERIOD_AMOUNT','PRIOR_PERIOD_AMOUNT','CURRENT_AMOUNT','PRIOR_AMOUNT','REPORT_PERIOD_END','REPORT_PERIOD_END_DELTA','YEAR_OVER_YEAR_DELTA','YEAR_OVER_YEAR_DELTA_PCT','PERIOD_OVER_PERIOD_DELTA_PCT') then 'period_ambiguous'
              else 'review_other'
            end as issue_type,
            case
              when f.metric_name_canonical is null then 'route to metric canonical suggester'
              when f.metric_name_canonical not in ({core_metrics_sql}) and f.metric_name_canonical not in ({extended_metrics_sql}) then 'route to long-tail metric review'
              when f.unit_canonical = 'CNY_UNKNOWN_SCALE' then 'route to unit-period normalization suggester'
              when f.period_label_canonical in ('CURRENT_PERIOD_AMOUNT','PRIOR_PERIOD_AMOUNT','CURRENT_AMOUNT','PRIOR_AMOUNT','REPORT_PERIOD_END','REPORT_PERIOD_END_DELTA','YEAR_OVER_YEAR_DELTA','YEAR_OVER_YEAR_DELTA_PCT','PERIOD_OVER_PERIOD_DELTA_PCT') then 'review period comparability before promotion'
              else 'manual review'
            end as suggested_action
          from financial_facts f
          left join documents d using (doc_id)
          left join table_chunks tc on f.table_chunk_id = tc.table_chunk_id
          where
            f.metric_name_canonical is null
            or f.metric_name_canonical not in ({research_metrics_sql})
            or f.unit_canonical = 'CNY_UNKNOWN_SCALE'
            or f.period_label_canonical in ('CURRENT_PERIOD_AMOUNT','PRIOR_PERIOD_AMOUNT','CURRENT_AMOUNT','PRIOR_AMOUNT','REPORT_PERIOD_END','REPORT_PERIOD_END_DELTA','YEAR_OVER_YEAR_DELTA','YEAR_OVER_YEAR_DELTA_PCT','PERIOD_OVER_PERIOD_DELTA_PCT')
        )
        select *
        from enriched
        order by issue_type, company_name_canonical, metric_name_raw, fact_id
        """
    )

    con.execute(
        f"COPY extended_financial_metrics_candidate TO '{(output_dir / 'extended_financial_metrics_candidate.csv').as_posix()}' (HEADER, DELIMITER ',')"
    )
    con.execute(
        f"COPY extended_financial_metrics_candidate TO '{(output_dir / 'extended_financial_metrics_candidate.parquet').as_posix()}' (FORMAT PARQUET)"
    )
    con.execute(
        f"COPY long_tail_metric_review_queue TO '{(output_dir / 'long_tail_metric_review_queue.csv').as_posix()}' (HEADER, DELIMITER ',')"
    )
    con.execute(
        f"COPY long_tail_metric_review_queue TO '{(output_dir / 'long_tail_metric_review_queue.parquet').as_posix()}' (FORMAT PARQUET)"
    )

    extended_rows = con.execute(
        """
        select
          fact_id, doc_id, company_name_canonical, report_year, report_type,
          metric_name_canonical, period_label_canonical, value_raw, value_numeric, value_normalized,
          unit_canonical, currency_canonical, page_no, heading_path, table_chunk_id,
          source_table_evidence_id, source_md_path, table_preview, confidence
        from extended_financial_metrics_candidate
        """
    ).fetchall()
    long_tail_rows = con.execute(
        """
        select
          fact_id, doc_id, coalesce(company_name_canonical, '') as company_name_canonical, report_year, report_type,
          coalesce(metric_name_canonical, metric_name_raw) as metric_name_canonical,
          coalesce(period_label_canonical, period_label) as period_label_canonical,
          value_raw, value_numeric, value_normalized,
          unit_canonical, currency_canonical, page_no, heading_path, table_chunk_id,
          source_table_evidence_id, source_md_path, coalesce(table_preview, '') as table_preview, confidence
        from long_tail_metric_review_queue
        """
    ).fetchall()
    extended_count = con.execute("select count(*) from extended_financial_metrics_candidate").fetchone()[0]
    long_tail_count = con.execute("select count(*) from long_tail_metric_review_queue").fetchone()[0]

    issue_rows = con.execute(
        """
        select issue_type, count(*)
        from long_tail_metric_review_queue
        group by 1
        order by 2 desc, 1
        """
    ).fetchall()
    con.close()

    extended_cards = _build_cards(extended_rows, "extended_financial_metrics_candidate", registry)
    long_tail_cards = _build_cards(long_tail_rows, "long_tail_metric_review_queue", registry)

    (evidence_cards_dir / "extended_candidate_cards.json").write_text(
        json_dumps([card.model_dump() for card in extended_cards]),
        encoding="utf-8",
    )
    (evidence_cards_dir / "long_tail_review_cards.json").write_text(
        json_dumps([card.model_dump() for card in long_tail_cards]),
        encoding="utf-8",
    )
    _write_jsonl(evidence_cards_dir / "extended_candidate_cards.jsonl", [card.model_dump() for card in extended_cards])
    _write_jsonl(evidence_cards_dir / "long_tail_review_cards.jsonl", [card.model_dump() for card in long_tail_cards])

    manifest_path = evidence_cards_dir / "manifest.json"
    manifest = {"datasets": []}
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["datasets"].extend(
        [
            {
                "name": "extended_financial_metrics_candidate",
                "row_count": len(extended_cards),
                "metrics": list(EXTENDED_METRICS),
                "file": str(evidence_cards_dir / "extended_candidate_cards.json"),
                "jsonl_file": str(evidence_cards_dir / "extended_candidate_cards.jsonl"),
            },
            {
                "name": "long_tail_metric_review_queue",
                "row_count": len(long_tail_cards),
                "metrics": [],
                "file": str(evidence_cards_dir / "long_tail_review_cards.json"),
                "jsonl_file": str(evidence_cards_dir / "long_tail_review_cards.jsonl"),
            },
        ]
    )
    manifest_path.write_text(json_dumps(manifest), encoding="utf-8")

    lines = [
        "# Candidate Exports Report",
        "",
        f"- extended_financial_metrics_candidate: {extended_count}",
        f"- long_tail_metric_review_queue: {long_tail_count}",
        f"- evidence_cards: {len(extended_cards) + len(long_tail_cards)}",
        "",
        "## Output Files",
        "",
        f"- `{output_dir / 'extended_financial_metrics_candidate.csv'}`",
        f"- `{output_dir / 'extended_financial_metrics_candidate.parquet'}`",
        f"- `{output_dir / 'long_tail_metric_review_queue.csv'}`",
        f"- `{output_dir / 'long_tail_metric_review_queue.parquet'}`",
        f"- `{evidence_cards_dir / 'extended_candidate_cards.json'}`",
        f"- `{evidence_cards_dir / 'extended_candidate_cards.jsonl'}`",
        f"- `{evidence_cards_dir / 'long_tail_review_cards.json'}`",
        f"- `{evidence_cards_dir / 'long_tail_review_cards.jsonl'}`",
        "",
        "## Long-tail Issue Breakdown",
        "",
        "| issue_type | count |",
        "|---|---:|",
    ]
    for issue_type, count in issue_rows:
        lines.append(f"| {issue_type} | {count} |")
    lines.extend(
        [
            "",
            "## Sample Extended Rows",
            "",
            "| company | metric | period | value_normalized | unit | page | review_status |",
            "|---|---|---|---:|---|---:|---|",
        ]
    )
    for card in extended_cards[:20]:
        lines.append(
            f"| {card.company_name_canonical} | {card.metric_name_canonical} | {card.period_label_canonical} | {card.value_normalized if card.value_normalized is not None else ''} | {card.unit_canonical or ''} | {card.page_no or ''} | {card.review_status} |"
        )
    lines.extend(
        [
            "",
            "## Sample Long-tail Rows",
            "",
            "| company | metric | period | unit | page | review_status |",
            "|---|---|---|---|---:|---|",
        ]
    )
    for card in long_tail_cards[:20]:
        lines.append(
            f"| {card.company_name_canonical} | {card.metric_name_canonical} | {card.period_label_canonical} | {card.unit_canonical or ''} | {card.page_no or ''} | {card.review_status} |"
        )
    (output_dir / "candidate_exports_report.md").write_text("\n".join(lines), encoding="utf-8")

    return CandidateExportResult(
        extended_rows=extended_count,
        long_tail_rows=long_tail_count,
        evidence_cards=len(extended_cards) + len(long_tail_cards),
    )
