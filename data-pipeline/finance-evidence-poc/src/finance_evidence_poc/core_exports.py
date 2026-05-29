from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

import duckdb
import pandas as pd

from .schema import EvidenceCardRecord
from .utils import PAGE_TAG_RE, json_dumps


FLOW_METRICS = (
    "营业收入",
    "归母净利润",
    "扣非归母净利润",
    "经营现金流净额",
    "基本每股收益",
    "稀释每股收益",
    "加权平均净资产收益率",
)

STOCK_METRICS = (
    "总资产",
    "归母净资产",
)


@dataclass
class CoreExportResult:
    core_flow_rows: int
    core_stock_rows: int
    evidence_cards: int


def _period_grain(period_label_canonical: str) -> str:
    if re.fullmatch(r"20\d{2}", period_label_canonical or ""):
        return "annual"
    if re.fullmatch(r"Q[1-4]", period_label_canonical or ""):
        return "quarterly"
    if re.fullmatch(r"20\d{2}-12-31", period_label_canonical or ""):
        return "year_end"
    return "other"


def _load_registry(registry_path: Path | None) -> dict[str, dict[str, str]]:
    if not registry_path or not registry_path.exists():
        return {}
    con = duckdb.connect(str(registry_path), read_only=True)
    rows = con.execute(
        """
        select company_id, canonical_name, display_name, coalesce(legal_name, ''), review_status
        from company_entities
        """
    ).fetchall()
    con.close()
    registry: dict[str, dict[str, str]] = {}
    for company_id, canonical_name, display_name, legal_name, review_status in rows:
        registry[canonical_name] = {
            "company_id": company_id,
            "display_name": display_name,
            "legal_name": legal_name,
            "review_status": review_status,
        }
    return registry


def _load_markdown_excerpt(md_path: Path, page_no: int | None) -> str:
    if not md_path.exists() or page_no is None:
        return ""
    lines = md_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    current_page = None
    page_lines: list[str] = []
    for line in lines:
        tag = PAGE_TAG_RE.match(line.strip())
        if tag:
            current_page = int(tag.group(1))
            continue
        if current_page == page_no:
            page_lines.append(line)
    return "\n".join(page_lines[:30]).strip()[:1600]


def _build_cards(
    rows: list[tuple],
    dataset_name: str,
    registry: dict[str, dict[str, str]],
) -> list[EvidenceCardRecord]:
    cards: list[EvidenceCardRecord] = []
    for row in rows:
        (
            fact_id,
            doc_id,
            company_name_canonical,
            report_year,
            report_type,
            metric_name_canonical,
            period_label_canonical,
            value_raw,
            value_numeric,
            value_normalized,
            unit_canonical,
            currency_canonical,
            page_no,
            heading_path,
            table_chunk_id,
            source_table_evidence_id,
            source_md_path,
            table_preview,
            confidence,
        ) = row
        entity = registry.get(company_name_canonical, {})
        card = EvidenceCardRecord(
            card_id=f"{dataset_name}:{fact_id}",
            fact_id=fact_id,
            dataset_name=dataset_name,
            company_id=entity.get("company_id"),
            company_name_canonical=company_name_canonical,
            company_display_name=entity.get("display_name"),
            company_legal_name=entity.get("legal_name") or None,
            metric_name_canonical=metric_name_canonical,
            period_label_canonical=period_label_canonical,
            period_grain=_period_grain(period_label_canonical),
            value_raw=value_raw,
            value_numeric=value_numeric,
            value_normalized=value_normalized,
            unit_canonical=unit_canonical,
            currency_canonical=currency_canonical,
            page_no=page_no,
            report_year=report_year,
            report_type=report_type,
            heading_path=heading_path,
            doc_id=doc_id,
            source_md_path=source_md_path,
            table_chunk_id=table_chunk_id,
            source_table_evidence_id=source_table_evidence_id,
            table_preview=table_preview,
            raw_markdown_excerpt=_load_markdown_excerpt(Path(source_md_path), page_no) if source_md_path else None,
            confidence=confidence,
            review_status=entity.get("review_status", "reviewed"),
        )
        cards.append(card)
    return cards


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    lines = [json_dumps(row) for row in rows]
    path.write_text("\n".join(lines), encoding="utf-8")


def build_core_exports(duckdb_path: Path, output_dir: Path, registry_path: Path | None = None) -> CoreExportResult:
    output_dir.mkdir(parents=True, exist_ok=True)
    evidence_cards_dir = output_dir / "evidence_cards"
    evidence_cards_dir.mkdir(parents=True, exist_ok=True)

    registry = _load_registry(registry_path)
    con = duckdb.connect(str(duckdb_path))
    flow_metrics_sql = ", ".join(f"'{metric}'" for metric in FLOW_METRICS)
    stock_metrics_sql = ", ".join(f"'{metric}'" for metric in STOCK_METRICS)

    core_sql = """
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
      from facts_for_research_v1 f
      left join documents d using (doc_id)
      left join table_chunks tc on f.table_chunk_id = tc.table_chunk_id
    )
    select
      fact_id,
      doc_id,
      company_name_canonical,
      report_year,
      report_type,
      metric_name_canonical,
      period_label_canonical,
      value_raw,
      value_numeric,
      value_normalized,
      unit_canonical,
      currency_canonical,
      page_no,
      heading_path,
      table_chunk_id,
      source_table_evidence_id,
      source_md_path,
      coalesce(table_preview, '') as table_preview,
      confidence
    from ranked
    where rn = 1
      and metric_name_canonical in ({metric_list})
      and {period_clause}
    order by company_name_canonical, metric_name_canonical, period_label_canonical, fact_id
    """

    con.execute(
        f"""
        create or replace table core_flow_metrics_final as
        {core_sql.format(
            metric_list=flow_metrics_sql,
            period_clause="regexp_matches(period_label_canonical, '^(20\\\\d{2}|Q[1-4])$')",
        )}
        """
    )
    con.execute(
        f"""
        create or replace table core_stock_metrics_final as
        {core_sql.format(
            metric_list=stock_metrics_sql,
            period_clause="right(period_label_canonical, 6) = '-12-31'",
        )}
        """
    )

    con.execute(
        f"COPY core_flow_metrics_final TO '{(output_dir / 'core_flow_metrics_final.parquet').as_posix()}' (FORMAT PARQUET)"
    )
    con.execute(
        f"COPY core_stock_metrics_final TO '{(output_dir / 'core_stock_metrics_final.parquet').as_posix()}' (FORMAT PARQUET)"
    )
    con.execute(
        f"COPY core_flow_metrics_final TO '{(output_dir / 'core_flow_metrics_final.csv').as_posix()}' (HEADER, DELIMITER ',')"
    )
    con.execute(
        f"COPY core_stock_metrics_final TO '{(output_dir / 'core_stock_metrics_final.csv').as_posix()}' (HEADER, DELIMITER ',')"
    )

    flow_rows = con.execute("select * from core_flow_metrics_final").fetchall()
    stock_rows = con.execute("select * from core_stock_metrics_final").fetchall()
    con.close()

    flow_cards = _build_cards(flow_rows, "core_flow_metrics_final", registry)
    stock_cards = _build_cards(stock_rows, "core_stock_metrics_final", registry)

    (evidence_cards_dir / "core_flow_cards.json").write_text(
        json_dumps([card.model_dump() for card in flow_cards]),
        encoding="utf-8",
    )
    (evidence_cards_dir / "core_stock_cards.json").write_text(
        json_dumps([card.model_dump() for card in stock_cards]),
        encoding="utf-8",
    )
    _write_jsonl(evidence_cards_dir / "core_flow_cards.jsonl", [card.model_dump() for card in flow_cards])
    _write_jsonl(evidence_cards_dir / "core_stock_cards.jsonl", [card.model_dump() for card in stock_cards])
    manifest = {
        "datasets": [
            {
                "name": "core_flow_metrics_final",
                "row_count": len(flow_cards),
                "metrics": list(FLOW_METRICS),
                "file": str(evidence_cards_dir / "core_flow_cards.json"),
                "jsonl_file": str(evidence_cards_dir / "core_flow_cards.jsonl"),
            },
            {
                "name": "core_stock_metrics_final",
                "row_count": len(stock_cards),
                "metrics": list(STOCK_METRICS),
                "file": str(evidence_cards_dir / "core_stock_cards.json"),
                "jsonl_file": str(evidence_cards_dir / "core_stock_cards.jsonl"),
            },
        ]
    }
    (evidence_cards_dir / "manifest.json").write_text(json_dumps(manifest), encoding="utf-8")

    report_lines = [
        "# Core Exports Report",
        "",
        f"- core_flow_metrics_final: {len(flow_cards)}",
        f"- core_stock_metrics_final: {len(stock_cards)}",
        f"- evidence_cards_dir: `{evidence_cards_dir}`",
        "",
        "## Output Files",
        "",
        f"- `{output_dir / 'core_flow_metrics_final.csv'}`",
        f"- `{output_dir / 'core_flow_metrics_final.parquet'}`",
        f"- `{output_dir / 'core_stock_metrics_final.csv'}`",
        f"- `{output_dir / 'core_stock_metrics_final.parquet'}`",
        f"- `{evidence_cards_dir / 'core_flow_cards.json'}`",
        f"- `{evidence_cards_dir / 'core_flow_cards.jsonl'}`",
        f"- `{evidence_cards_dir / 'core_stock_cards.json'}`",
        f"- `{evidence_cards_dir / 'core_stock_cards.jsonl'}`",
        f"- `{evidence_cards_dir / 'manifest.json'}`",
        "",
        "## Sample Flow Rows",
        "",
        "| company | metric | period | value_normalized | unit | page |",
        "|---|---|---|---:|---|---:|",
    ]
    for card in flow_cards[:20]:
        report_lines.append(
            f"| {card.company_name_canonical} | {card.metric_name_canonical} | {card.period_label_canonical} | {card.value_normalized if card.value_normalized is not None else ''} | {card.unit_canonical or ''} | {card.page_no or ''} |"
        )
    report_lines.extend(
        [
            "",
            "## Sample Stock Rows",
            "",
            "| company | metric | period | value_normalized | unit | page |",
            "|---|---|---|---:|---|---:|",
        ]
    )
    for card in stock_cards[:20]:
        report_lines.append(
            f"| {card.company_name_canonical} | {card.metric_name_canonical} | {card.period_label_canonical} | {card.value_normalized if card.value_normalized is not None else ''} | {card.unit_canonical or ''} | {card.page_no or ''} |"
        )
    (output_dir / "core_exports_report.md").write_text("\n".join(report_lines), encoding="utf-8")

    return CoreExportResult(
        core_flow_rows=len(flow_cards),
        core_stock_rows=len(stock_cards),
        evidence_cards=len(flow_cards) + len(stock_cards),
    )
