from __future__ import annotations

import json
import re
from collections import defaultdict

from .schema import ContentChunkRecord, DocumentRecord, EvidenceBlockRecord, TableChunkRecord, TableEvidenceRecord
from .utils import json_dumps, sha256_text


def _parse_json(value: str):
    if not value:
        return None
    try:
        return json.loads(value)
    except Exception:
        return None


def _semantic_role_for_text(heading: str | None, text: str, block_type: str) -> tuple[str, str]:
    heading = (heading or "").strip()
    text = (text or "").strip()
    joined = f"{heading} {text}".strip()
    if block_type in {"header", "footer", "page_number"}:
        return "noise", "noise"
    if not text:
        return "noise", "noise"
    if re.fullmatch(r"[0-9 /.-]+", text):
        return "noise", "noise"
    if text.startswith("![]("):
        return "noise", "noise"
    if len(text) <= 2 and heading == "":
        return "noise", "noise"
    if "目录" in heading or ("第一节" in text and "..." in text):
        return "toc", "toc"
    if "审计意见" in heading or "审计报告" in heading:
        return "narrative_report", "audit_text"
    if "公司信息" in heading or "联系人和联系方式" in heading or "信息披露及备置地点" in heading:
        return "narrative_report", "company_info"
    if "股东" in heading:
        return "narrative_report", "shareholder_info"
    if "主要会计数据" in heading or "主要财务指标" in heading:
        return "financial_statement", "financial_summary"
    if "资产负债表" in joined or "利润表" in joined or "现金流量表" in joined:
        return "financial_statement", "financial_statement"
    if "风险" in heading:
        return "narrative_report", "risk_text"
    if block_type == "list":
        return "narrative_report", "list"
    return "narrative_report", "text"


def _quality_score(anchor_level: str, text: str) -> float:
    score = {"A": 1.0, "B": 0.8, "C": 0.6, "D": 0.4, "E": 0.2}.get(anchor_level, 0.0)
    if len(text or "") > 200:
        score += 0.05
    return min(score, 1.0)


def _is_noise_text(text: str) -> bool:
    stripped = (text or "").strip()
    if not stripped:
        return True
    if stripped.startswith("![]("):
        return True
    if re.fullmatch(r"[0-9 /.-]+", stripped):
        return True
    if len(stripped) <= 2:
        return True
    return False


def build_content_chunks(documents: list[DocumentRecord], evidence_blocks: list[EvidenceBlockRecord]) -> list[ContentChunkRecord]:
    docs_by_id = {doc.doc_id: doc for doc in documents}
    grouped: dict[tuple[str, int | None, str | None, str], list[EvidenceBlockRecord]] = defaultdict(list)
    chunks: list[ContentChunkRecord] = []

    for record in evidence_blocks:
        doc = docs_by_id[record.doc_id]
        if record.block_type == "table":
            continue
        role, _ = _semantic_role_for_text(record.heading_path, record.text_excerpt or "", record.block_type)
        if doc.source_kind == "legacy_md":
            role = "weak_text"
        key = (record.doc_id, record.page_no, record.heading_path, role)
        grouped[key].append(record)

    rank = {"A": 0, "B": 1, "C": 2, "D": 3, "E": 4}
    for (doc_id, page_no, heading_path, role), records in grouped.items():
        records = sorted(records, key=lambda item: (item.line_start or 0, item.evidence_id))
        subgroups: list[list[EvidenceBlockRecord]] = []
        current: list[EvidenceBlockRecord] = []
        prev_end = None
        max_chars = 1200
        current_chars = 0

        for record in records:
            excerpt = (record.text_excerpt or "").strip()
            gap = None
            if prev_end is not None and record.line_start is not None:
                gap = record.line_start - prev_end
            should_split = False
            if current:
                if gap is not None and gap > 8:
                    should_split = True
                if current_chars >= max_chars:
                    should_split = True
                if role == "noise":
                    should_split = True
            if should_split:
                subgroups.append(current)
                current = []
                current_chars = 0
            current.append(record)
            current_chars += len(excerpt)
            prev_end = record.line_end if record.line_end is not None else prev_end
        if current:
            subgroups.append(current)

        for group in subgroups:
            chunk_parts: list[str] = []
            evidence_ids: list[str] = []
            line_start = None
            line_end = None
            anchor_level = "A"
            for record in group:
                if record.text_excerpt:
                    chunk_parts.append(record.text_excerpt.strip())
                evidence_ids.append(record.evidence_id)
                if record.line_start is not None:
                    line_start = record.line_start if line_start is None else min(line_start, record.line_start)
                if record.line_end is not None:
                    line_end = record.line_end if line_end is None else max(line_end, record.line_end)
                if rank[record.anchor_level] > rank[anchor_level]:
                    anchor_level = record.anchor_level

            text_content = "\n".join(part for part in chunk_parts if part).strip()
            if not text_content:
                continue
        chunk_type = group[0].block_type if group[0].block_type in {
            "list",
        } else "text"
        if role == "toc":
            chunk_type = "toc"
        elif role == "noise":
            chunk_type = "noise"
        elif role == "weak_text":
            chunk_type = "weak_text"
        elif heading_path and "公司信息" in heading_path:
            chunk_type = "company_info"
        elif heading_path and "股东" in heading_path:
            chunk_type = "shareholder_info"
        elif heading_path and "风险" in heading_path:
            chunk_type = "risk_text"
        elif heading_path and ("主要会计数据" in heading_path or "主要财务指标" in heading_path):
            chunk_type = "financial_summary"
        elif heading_path and ("审计意见" in heading_path or "审计报告" in heading_path):
            chunk_type = "audit_text"
        searchable = True
        if role in {"noise", "weak_text"}:
            searchable = False
        if _is_noise_text(text_content):
            searchable = False
        chunks.append(
            ContentChunkRecord(
                    chunk_id=f"{doc_id}:chunk:{page_no or 'na'}:{sha256_text((heading_path or '') + text_content)[:12]}",
                    doc_id=doc_id,
                    chunk_type=chunk_type,  # type: ignore[arg-type]
                    semantic_role=role,
                    anchor_level=anchor_level,  # type: ignore[arg-type]
                    page_no=page_no,
                    page_idx=page_no - 1 if page_no else None,
                    heading_path=heading_path,
                    line_start=line_start,
                    line_end=line_end,
                    source_evidence_ids_json=json_dumps(evidence_ids),
                text_content=text_content,
                text_sha256=sha256_text(text_content),
                quality_score=_quality_score(anchor_level, text_content),
                is_searchable=searchable,
                needs_review=(anchor_level in {"D", "E"}),
                metadata_json=json_dumps(
                    {
                        "source_kind": docs_by_id[doc_id].source_kind,
                        "source_evidence_count": len(evidence_ids),
                        }
                    ),
                )
            )
    return chunks


def build_table_chunks(documents: list[DocumentRecord], table_evidence: list[TableEvidenceRecord], markdown_by_doc: dict[str, str]) -> list[TableChunkRecord]:
    docs_by_id = {doc.doc_id: doc for doc in documents}
    table_chunks: list[TableChunkRecord] = []
    table_html_re = re.compile(r"<table\b.*?</table>", flags=re.IGNORECASE | re.DOTALL)
    html_cache: dict[str, list[str]] = {}

    for table in table_evidence:
        if table.doc_id not in html_cache:
            html_cache[table.doc_id] = [match.group(0) for match in table_html_re.finditer(markdown_by_doc.get(table.doc_id, ""))]
        html_list = html_cache[table.doc_id]
        table_html = html_list[table.table_index - 1] if 0 <= table.table_index - 1 < len(html_list) else None
        matched = _parse_json(table.matched_financial_names_json) or []
        metadata = _parse_json(table.metadata_json) or {}
        table_text = table.preview or ""
        heading = (table.heading_path or "").strip()
        joined = f"{heading} {table_text}".strip()
        hard_non_financial = [
            "释义",
            "常用词语释义",
            "公司信息",
            "联系人和联系方式",
            "信息披露及备置地点",
            "注册变更情况",
            "其他有关资料",
            "备查文件目录",
            "股票简况",
        ]
        financial_titles = [
            "资产负债表",
            "利润表",
            "现金流量表",
            "所有者权益变动表",
            "主要会计数据",
            "主要财务指标",
            "非经常性损益",
            "营业收入",
            "分行业",
            "分产品",
            "分地区",
            "前十名股东",
            "股东情况",
        ]
        analytical_titles = [
            "分行业",
            "分产品",
            "分地区",
            "前十名股东",
            "股东情况",
            "主营业务分析",
            "主营业务收入",
            "营业收入构成",
            "风险覆盖率",
            "净资本",
            "资本杠杆率",
            "流动性覆盖率",
            "净稳定资金率",
        ]
        strong_financial_titles = [
            "资产负债表",
            "利润表",
            "现金流量表",
            "所有者权益变动表",
            "主要会计数据",
            "主要财务指标",
            "非经常性损益",
            "分季度主要财务指标",
        ]
        role = "table"
        if not any(key in heading for key in hard_non_financial) and not any(key in joined for key in hard_non_financial):
            if any(name in joined for name in strong_financial_titles):
                role = "financial_statement"
            elif matched and any(name in matched for name in strong_financial_titles):
                role = "financial_statement"
            elif any(name in joined for name in analytical_titles):
                role = "analytical_table"
            elif matched and any(name in matched for name in analytical_titles):
                role = "analytical_table"
            elif any(name in joined for name in financial_titles):
                role = "financial_table_candidate"
        table_chunks.append(
            TableChunkRecord(
                table_chunk_id=f"{table.doc_id}:table_chunk:{table.table_index}",
                doc_id=table.doc_id,
                table_index=table.table_index,
                semantic_role=role,
                anchor_level=table.anchor_level,
                page_no=table.page_no,
                page_idx=table.page_idx,
                heading_path=table.heading_path,
                line_start=table.line_start,
                line_end=table.line_end,
                source_table_evidence_id=table.table_evidence_id,
                table_html=table_html,
                table_text=table_text,
                table_sha256=sha256_text(table_text or table_html or ""),
                unit=metadata.get("unit"),
                matched_financial_names_json=table.matched_financial_names_json,
                quality_score=1.0 if table.anchor_level == "A" else 0.8,
                is_searchable=(docs_by_id[table.doc_id].source_kind != "legacy_md"),
                needs_review=(docs_by_id[table.doc_id].source_kind == "legacy_md"),
                metadata_json=json_dumps(
                    {
                        "source_kind": docs_by_id[table.doc_id].source_kind,
                        "source_image_path": table.source_image_path,
                        "rows": metadata.get("rows"),
                        "cells": metadata.get("cells"),
                        "numeric_ratio": metadata.get("numeric_ratio"),
                        "empty_ratio": metadata.get("empty_ratio"),
                    }
                ),
            )
        )
    return table_chunks
