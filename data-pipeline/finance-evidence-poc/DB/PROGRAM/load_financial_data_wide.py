#!/usr/bin/env python3
"""Load financial_data.json files into PostgreSQL wide metric tables.

同一份财报以 task_id 作为 merge 键：
1. ods_financial_report 按 task_id upsert。
2. dim_financial_metric_slot、ods_financial_metric_wide 按 report_id 删除后重插。

这样脚本可重复执行，financial_data.json 重新生成后再次进数会覆盖同一份财报的数据。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).resolve().parents[2]
DML_DIR = BASE_DIR / "DB" / "DML"
sys.path.insert(0, str(DML_DIR))

from postgresql_connect import get_connection  # noqa: E402


SCHEMA_NAME = "ai_platform"
REPORT_TABLE = f"{SCHEMA_NAME}.ods_financial_report"
SLOT_TABLE = f"{SCHEMA_NAME}.dim_financial_metric_slot"
WIDE_TABLE = f"{SCHEMA_NAME}.ods_financial_metric_wide"
MAX_SLOTS = 200


REPORT_UPSERT_SQL = f"""
INSERT INTO {REPORT_TABLE} (
    task_id,
    doc_id,
    filename,
    source_file,
    source_result_dir,
    company_name,
    company_name_canonical,
    stock_code,
    stock_name,
    report_year,
    report_kind,
    industry_profile,
    schema_version,
    rule_version,
    generated_at,
    summary,
    warnings,
    table_count,
    table_index,
    raw_metadata,
    record_hash,
    updated_at
)
VALUES (
    %(task_id)s,
    %(doc_id)s,
    %(filename)s,
    %(source_file)s,
    %(source_result_dir)s,
    %(company_name)s,
    %(company_name_canonical)s,
    %(stock_code)s,
    %(stock_name)s,
    %(report_year)s,
    %(report_kind)s,
    %(industry_profile)s,
    %(schema_version)s,
    %(rule_version)s,
    %(generated_at)s,
    %(summary)s,
    %(warnings)s,
    %(table_count)s,
    %(table_index)s,
    %(raw_metadata)s,
    %(record_hash)s,
    NOW()
)
ON CONFLICT (task_id)
DO UPDATE SET
    doc_id = EXCLUDED.doc_id,
    filename = EXCLUDED.filename,
    source_file = EXCLUDED.source_file,
    source_result_dir = EXCLUDED.source_result_dir,
    company_name = EXCLUDED.company_name,
    company_name_canonical = EXCLUDED.company_name_canonical,
    stock_code = EXCLUDED.stock_code,
    stock_name = EXCLUDED.stock_name,
    report_year = EXCLUDED.report_year,
    report_kind = EXCLUDED.report_kind,
    industry_profile = EXCLUDED.industry_profile,
    schema_version = EXCLUDED.schema_version,
    rule_version = EXCLUDED.rule_version,
    generated_at = EXCLUDED.generated_at,
    summary = EXCLUDED.summary,
    warnings = EXCLUDED.warnings,
    table_count = EXCLUDED.table_count,
    table_index = EXCLUDED.table_index,
    raw_metadata = EXCLUDED.raw_metadata,
    record_hash = EXCLUDED.record_hash,
    updated_at = NOW()
RETURNING report_id;
"""


SLOT_INSERT_SQL = f"""
INSERT INTO {SLOT_TABLE} (
    report_id,
    task_id,
    fact_type,
    statement_id,
    statement_type,
    statement_name,
    scope,
    scope_name,
    title,
    slot_no,
    item_order,
    metric_name_raw,
    metric_name_canonical,
    unit,
    scale,
    currency,
    table_index,
    line,
    pdf_page_index,
    pdf_page_number,
    bbox,
    source_image_path,
    source_caption,
    source_footnote,
    source_heading,
    source_preview,
    source_evidence,
    source,
    raw_item,
    updated_at
)
VALUES (
    %(report_id)s,
    %(task_id)s,
    %(fact_type)s,
    %(statement_id)s,
    %(statement_type)s,
    %(statement_name)s,
    %(scope)s,
    %(scope_name)s,
    %(title)s,
    %(slot_no)s,
    %(item_order)s,
    %(metric_name_raw)s,
    %(metric_name_canonical)s,
    %(unit)s,
    %(scale)s,
    %(currency)s,
    %(table_index)s,
    %(line)s,
    %(pdf_page_index)s,
    %(pdf_page_number)s,
    %(bbox)s,
    %(source_image_path)s,
    %(source_caption)s,
    %(source_footnote)s,
    %(source_heading)s,
    %(source_preview)s,
    %(source_evidence)s,
    %(source)s,
    %(raw_item)s,
    NOW()
);
"""


VALUE_COLUMNS = [f"value{i}" for i in range(1, MAX_SLOTS + 1)]
WIDE_COLUMNS = [
    "report_id",
    "task_id",
    "doc_id",
    "filename",
    "company_name",
    "company_name_canonical",
    "stock_code",
    "stock_name",
    "report_year",
    "report_kind",
    "industry_profile",
    "fact_type",
    "statement_id",
    "statement_type",
    "statement_name",
    "scope",
    "scope_name",
    "title",
    "period_label",
    "period_label_canonical",
    "column_label",
    "unit",
    "scale",
    "currency",
    *VALUE_COLUMNS,
    "raw_values",
    "sources",
    "table_indexes",
    "pdf_page_numbers",
    "source_evidence",
    "raw_row",
    "record_hash",
    "updated_at",
]

WIDE_INSERT_SQL = f"""
INSERT INTO {WIDE_TABLE} (
    {", ".join(WIDE_COLUMNS)}
)
VALUES (
    {", ".join("%(" + col + ")s" for col in WIDE_COLUMNS[:-1])},
    NOW()
);
"""


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).replace("\u3000", " ").replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip()


def json_value(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


def sha256_payload(value: Any) -> str:
    return hashlib.sha256(json_value(value).encode("utf-8")).hexdigest()


def parse_generated_at(value: Any) -> datetime | None:
    if not value:
        return None
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def infer_names(filename: str) -> tuple[str | None, str | None, str | None]:
    text = clean_text(filename)
    stem = Path(text).stem if text else ""
    stock_code = None
    match = re.search(r"(?<!\d)([036]\d{5})(?!\d)", stem)
    if match:
        stock_code = match.group(1)
    stock_name = None
    company_name = None
    if "：" in stem:
        left, _right = stem.split("：", 1)
        stock_name = clean_text(left) or None
    elif ":" in stem:
        left, _right = stem.split(":", 1)
        stock_name = clean_text(left) or None
    company_name = stock_name
    return company_name, stock_code, stock_name


def discover_financial_data(results_dir: Path, task_ids: set[str] | None = None) -> list[Path]:
    paths = []
    for path in sorted(results_dir.glob("*/financial_data.json")):
        if task_ids and path.parent.name not in task_ids:
            continue
        paths.append(path)
    return paths


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def load_json_if_exists(path: Path) -> Any:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def build_table_evidence_lookup(table_index_data: Any) -> dict[int, dict[str, Any]]:
    lookup = {}
    if not isinstance(table_index_data, list):
        return lookup
    for item in table_index_data:
        if not isinstance(item, dict):
            continue
        try:
            key = int(item.get("table_index"))
        except (TypeError, ValueError):
            continue
        lookup[key] = item
    return lookup


def table_evidence_for_source(source: dict[str, Any], lookup: dict[int, dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(source, dict):
        return {}
    try:
        table_no = int(source.get("table_index"))
    except (TypeError, ValueError):
        return {}
    return lookup.get(table_no) or {}


def compact_evidence(evidence: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(evidence, dict):
        return {}
    keys = [
        "table_index",
        "line",
        "pdf_page_index",
        "pdf_page_number",
        "bbox",
        "source_image_path",
        "source_caption",
        "source_footnote",
        "heading",
        "preview",
        "table_type",
        "matched_financial_names",
        "suspect_reasons",
    ]
    return {key: evidence.get(key) for key in keys if key in evidence}


def column_labels(statement: dict[str, Any]) -> dict[str, str]:
    labels = {}
    for column in statement.get("columns") or []:
        if not isinstance(column, dict):
            continue
        key = clean_text(column.get("key") or column.get("period"))
        if key:
            labels[key] = clean_text(column.get("label"))
    return labels


def first_source(item: dict[str, Any]) -> dict[str, Any]:
    sources = item.get("sources") or {}
    if isinstance(sources, dict):
        for value in sources.values():
            if isinstance(value, dict):
                return value
    return {}


def period_set(items: list[dict[str, Any]]) -> list[str]:
    seen = []
    for item in items:
        values = item.get("values") or {}
        if not isinstance(values, dict):
            continue
        for period in values:
            key = clean_text(period)
            if key and key not in seen:
                seen.append(key)
    return seen


def report_row(data: dict[str, Any], path: Path, table_index_data: Any) -> dict[str, Any]:
    task_id = clean_text(data.get("task_id")) or path.parent.name
    filename = clean_text(data.get("filename"))
    company_name, stock_code, stock_name = infer_names(filename)
    raw_metadata = {
        "schema_version": data.get("schema_version"),
        "rule_version": data.get("rule_version"),
        "classification_evidence_count": len(data.get("classification_evidence") or []),
        "llm_table_judgment_count": len(data.get("llm_table_judgments") or []),
    }
    payload = {
        "task_id": task_id,
        "filename": filename,
        "report_year": data.get("report_year"),
        "report_kind": data.get("report_kind"),
        "schema_version": data.get("schema_version"),
        "rule_version": data.get("rule_version"),
    }
    return {
        "task_id": task_id,
        "doc_id": task_id,
        "filename": filename,
        "source_file": str(path),
        "source_result_dir": str(path.parent),
        "company_name": company_name,
        "company_name_canonical": company_name,
        "stock_code": stock_code,
        "stock_name": stock_name,
        "report_year": data.get("report_year"),
        "report_kind": data.get("report_kind"),
        "industry_profile": data.get("industry_profile"),
        "schema_version": data.get("schema_version"),
        "rule_version": data.get("rule_version"),
        "generated_at": parse_generated_at(data.get("generated_at")),
        "summary": json_value(data.get("summary") or {}),
        "warnings": json_value(data.get("warnings") or []),
        "table_count": len(table_index_data) if isinstance(table_index_data, list) else 0,
        "table_index": json_value(table_index_data or []),
        "raw_metadata": json_value(raw_metadata),
        "record_hash": sha256_payload(payload),
    }


def build_groups(data: dict[str, Any]) -> list[dict[str, Any]]:
    groups: list[dict[str, Any]] = []
    for statement in data.get("statements") or []:
        if not isinstance(statement, dict):
            continue
        items = [item for item in statement.get("items") or [] if isinstance(item, dict)]
        groups.append(
            {
                "fact_type": "statement_item",
                "statement_id": statement.get("statement_id"),
                "statement_type": statement.get("statement_type"),
                "statement_name": statement.get("statement_name"),
                "scope": statement.get("scope"),
                "scope_name": statement.get("scope_name"),
                "title": statement.get("title"),
                "unit": statement.get("unit"),
                "scale": statement.get("scale"),
                "currency": statement.get("currency"),
                "items": items,
                "periods": period_set(items),
                "column_labels": column_labels(statement),
            }
        )
    metrics = [item for item in data.get("key_metrics") or [] if isinstance(item, dict)]
    if metrics:
        groups.append(
            {
                "fact_type": "key_metric",
                "statement_id": "key_metrics",
                "statement_type": None,
                "statement_name": "主要财务指标",
                "scope": None,
                "scope_name": None,
                "title": "主要会计数据和财务指标",
                "unit": None,
                "scale": None,
                "currency": None,
                "items": metrics,
                "periods": period_set(metrics),
                "column_labels": {},
            }
        )
    return groups


def build_slot_rows(
    report_id: int,
    task_id: str,
    group: dict[str, Any],
    table_lookup: dict[int, dict[str, Any]],
) -> list[dict[str, Any]]:
    rows = []
    for idx, item in enumerate(group["items"][:MAX_SLOTS], start=1):
        source = first_source(item)
        evidence = table_evidence_for_source(source, table_lookup)
        source_with_evidence = dict(source)
        if evidence:
            source_with_evidence.update(compact_evidence(evidence))
        rows.append(
            {
                "report_id": report_id,
                "task_id": task_id,
                "fact_type": group["fact_type"],
                "statement_id": group["statement_id"],
                "statement_type": group["statement_type"],
                "statement_name": group["statement_name"],
                "scope": group["scope"],
                "scope_name": group["scope_name"],
                "title": group["title"],
                "slot_no": idx,
                "item_order": idx,
                "metric_name_raw": clean_text(item.get("name")),
                "metric_name_canonical": clean_text(item.get("canonical_name")) or None,
                "unit": item.get("unit") if item.get("unit") is not None else group["unit"],
                "scale": item.get("scale") if item.get("scale") is not None else group["scale"],
                "currency": item.get("currency") if item.get("currency") is not None else group["currency"],
                "table_index": source.get("table_index"),
                "line": source.get("line"),
                "pdf_page_index": evidence.get("pdf_page_index"),
                "pdf_page_number": evidence.get("pdf_page_number"),
                "bbox": json_value(evidence.get("bbox")) if evidence.get("bbox") is not None else None,
                "source_image_path": evidence.get("source_image_path"),
                "source_caption": json_value(evidence.get("source_caption") or []),
                "source_footnote": json_value(evidence.get("source_footnote") or []),
                "source_heading": evidence.get("heading"),
                "source_preview": evidence.get("preview"),
                "source_evidence": json_value(compact_evidence(evidence)),
                "source": json_value(source_with_evidence),
                "raw_item": json_value(item),
            }
        )
    return rows


def build_wide_rows(
    report_id: int,
    report: dict[str, Any],
    group: dict[str, Any],
    table_lookup: dict[int, dict[str, Any]],
) -> list[dict[str, Any]]:
    rows = []
    items = group["items"][:MAX_SLOTS]
    for period in group["periods"]:
        row = {
            "report_id": report_id,
            "task_id": report["task_id"],
            "doc_id": report["doc_id"],
            "filename": report["filename"],
            "company_name": report["company_name"],
            "company_name_canonical": report["company_name_canonical"],
            "stock_code": report["stock_code"],
            "stock_name": report["stock_name"],
            "report_year": report["report_year"],
            "report_kind": report["report_kind"],
            "industry_profile": report["industry_profile"],
            "fact_type": group["fact_type"],
            "statement_id": group["statement_id"],
            "statement_type": group["statement_type"],
            "statement_name": group["statement_name"],
            "scope": group["scope"],
            "scope_name": group["scope_name"],
            "title": group["title"],
            "period_label": period,
            "period_label_canonical": period,
            "column_label": group["column_labels"].get(period),
            "unit": group["unit"],
            "scale": group["scale"],
            "currency": group["currency"],
            "raw_values": {},
            "sources": {},
            "table_indexes": [],
            "pdf_page_numbers": [],
            "source_evidence": {},
            "raw_row": {},
        }
        for col in VALUE_COLUMNS:
            row[col] = None
        for idx, item in enumerate(items, start=1):
            values = item.get("values") or {}
            if period not in values:
                continue
            value_column = f"value{idx}"
            raw_values = item.get("raw_values") or {}
            sources = item.get("sources") or {}
            source = sources.get(period)
            evidence = table_evidence_for_source(source, table_lookup) if isinstance(source, dict) else {}
            row[value_column] = values.get(period)
            row["raw_values"][value_column] = raw_values.get(period)
            row["sources"][value_column] = source
            if evidence:
                row["source_evidence"][value_column] = compact_evidence(evidence)
                table_no = evidence.get("table_index")
                page_no = evidence.get("pdf_page_number")
                if table_no is not None and table_no not in row["table_indexes"]:
                    row["table_indexes"].append(table_no)
                if page_no is not None and page_no not in row["pdf_page_numbers"]:
                    row["pdf_page_numbers"].append(page_no)
        row["raw_row"] = {
            "fact_type": group["fact_type"],
            "statement_id": group["statement_id"],
            "period": period,
            "slot_count": len(items),
        }
        row["record_hash"] = sha256_payload(
            {
                "report_id": report_id,
                "fact_type": group["fact_type"],
                "statement_id": group["statement_id"],
                "scope": group["scope"],
                "period": period,
            }
        )
        row["raw_values"] = json_value(row["raw_values"])
        row["sources"] = json_value(row["sources"])
        row["table_indexes"] = json_value(row["table_indexes"])
        row["pdf_page_numbers"] = json_value(row["pdf_page_numbers"])
        row["source_evidence"] = json_value(row["source_evidence"])
        row["raw_row"] = json_value(row["raw_row"])
        rows.append(row)
    return rows


def merge_one(cursor: Any, path: Path, dry_run: bool = False) -> dict[str, Any]:
    data = load_json(path)
    table_index_data = load_json_if_exists(path.parent / "table_index.json")
    table_lookup = build_table_evidence_lookup(table_index_data)
    report = report_row(data, path, table_index_data)
    groups = build_groups(data)
    slot_count = sum(min(len(group["items"]), MAX_SLOTS) for group in groups)
    wide_count = sum(len(group["periods"]) for group in groups)
    overflow = sum(max(0, len(group["items"]) - MAX_SLOTS) for group in groups)
    if dry_run:
        return {
            "task_id": report["task_id"],
            "status": "dry_run",
            "groups": len(groups),
            "slot_rows": slot_count,
            "wide_rows": wide_count,
            "overflow_items": overflow,
            "path": str(path),
        }

    cursor.execute(REPORT_UPSERT_SQL, report)
    report_id = cursor.fetchone()["report_id"]

    cursor.execute(f"DELETE FROM {SLOT_TABLE} WHERE report_id = %s", (report_id,))
    cursor.execute(f"DELETE FROM {WIDE_TABLE} WHERE report_id = %s", (report_id,))

    inserted_slots = 0
    inserted_wide = 0
    for group in groups:
        for slot_row in build_slot_rows(report_id, report["task_id"], group, table_lookup):
            cursor.execute(SLOT_INSERT_SQL, slot_row)
            inserted_slots += 1
        for wide_row in build_wide_rows(report_id, report, group, table_lookup):
            cursor.execute(WIDE_INSERT_SQL, wide_row)
            inserted_wide += 1

    return {
        "task_id": report["task_id"],
        "report_id": report_id,
        "status": "merged",
        "groups": len(groups),
        "slot_rows": inserted_slots,
        "wide_rows": inserted_wide,
        "overflow_items": overflow,
        "path": str(path),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--results-dir",
        default="/home/maoyd/backups/pdf2md_web_backup_20260502_191427/results",
        help="包含 results/<task_id>/financial_data.json 的目录",
    )
    parser.add_argument("--task-id", action="append", default=[], help="只处理指定 task_id，可重复传入")
    parser.add_argument("--limit", type=int, default=0, help="最多处理多少个 financial_data.json")
    parser.add_argument("--dry-run", action="store_true", help="只统计将要写入的数据，不连接写表")
    args = parser.parse_args(argv)

    results_dir = Path(args.results_dir)
    task_ids = set(args.task_id) if args.task_id else None
    paths = discover_financial_data(results_dir, task_ids=task_ids)
    if args.limit:
        paths = paths[: args.limit]

    summary = {
        "results_dir": str(results_dir),
        "files": len(paths),
        "merged": 0,
        "failed": 0,
        "slot_rows": 0,
        "wide_rows": 0,
        "overflow_items": 0,
    }

    if args.dry_run:
        for path in paths:
            info = merge_one(None, path, dry_run=True)
            summary["slot_rows"] += info["slot_rows"]
            summary["wide_rows"] += info["wide_rows"]
            summary["overflow_items"] += info["overflow_items"]
            print(json.dumps(info, ensure_ascii=False))
        print(json.dumps({"summary": summary}, ensure_ascii=False))
        return 0

    with get_connection() as conn:
        with conn.cursor() as cursor:
            for path in paths:
                try:
                    info = merge_one(cursor, path)
                    summary["merged"] += 1
                    summary["slot_rows"] += info["slot_rows"]
                    summary["wide_rows"] += info["wide_rows"]
                    summary["overflow_items"] += info["overflow_items"]
                    print(json.dumps(info, ensure_ascii=False))
                except Exception as exc:
                    summary["failed"] += 1
                    print(json.dumps({"status": "error", "path": str(path), "error": str(exc)}, ensure_ascii=False))

    print(json.dumps({"summary": summary}, ensure_ascii=False))
    return 1 if summary["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
