from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional

from .schema import DocumentRecord, EvidenceBlockRecord, TableEvidenceRecord
from .utils import PAGE_TAG_RE, clean_text, compact_text, detect_report_info, first_meaningful_line, json_dumps, load_json_file, sanitize_company_name, sha256_text

TABLE_HTML_RE = re.compile(r"<table\b.*?</table>", flags=re.IGNORECASE | re.DOTALL)
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
COMPANY_RE = re.compile(r"(股份有限公司|有限责任公司|有限公司|集团|银行|证券|保险|CORPORATION|COMPANY|LIMITED)", re.I)


@dataclass
class ParsedMarkdown:
    text: str
    lines: list[str]
    compact_lines: list[str]
    page_line_starts: dict[int, int]
    heading_by_line: dict[int, str]


def discover_markdown_sources(root: Path) -> list[tuple[str, Path]]:
    discovered: list[tuple[str, Path]] = []
    if not root.exists():
        return discovered
    for child in sorted(root.iterdir()):
        if child.is_dir() and (child / "result.md").exists():
            discovered.append(("structured_result", child / "result.md"))
        elif child.is_file() and child.suffix == ".md":
            discovered.append(("legacy_md", child))
    return discovered


def parse_markdown(md_path: Path) -> ParsedMarkdown:
    text = md_path.read_text(encoding="utf-8", errors="ignore")
    lines = text.splitlines()
    page_line_starts: dict[int, int] = {}
    heading_by_line: dict[int, str] = {}
    current_heading = ""
    for idx, line in enumerate(lines, start=1):
        tag = PAGE_TAG_RE.match(line.strip())
        if tag:
            page_line_starts[int(tag.group(1))] = idx
            continue
        match = HEADING_RE.match(line.strip())
        if match:
            current_heading = match.group(2).strip()
        if current_heading:
            heading_by_line[idx] = current_heading
    return ParsedMarkdown(
        text=text,
        lines=lines,
        compact_lines=[compact_text(line) for line in lines],
        page_line_starts=page_line_starts,
        heading_by_line=heading_by_line,
    )


def page_ranges(parsed: ParsedMarkdown) -> dict[int, tuple[int, int]]:
    pages = sorted(parsed.page_line_starts.items())
    ranges: dict[int, tuple[int, int]] = {}
    if not pages:
        return ranges
    for idx, (page_no, start) in enumerate(pages):
        if idx + 1 < len(pages):
            end = pages[idx + 1][1] - 1
        else:
            end = len(parsed.lines)
        ranges[page_no] = (start, end)
    return ranges


def heading_for_line(parsed: ParsedMarkdown, line_no: Optional[int]) -> Optional[str]:
    if not line_no:
        return None
    return parsed.heading_by_line.get(line_no)


def anchor_level(page_no: Optional[int], bbox: bool, line_start: Optional[int]) -> str:
    if page_no and bbox and line_start:
        return "A"
    if page_no and (bbox or line_start):
        return "B"
    if page_no:
        return "C"
    if line_start:
        return "D"
    return "E"


def infer_company_name(parsed: ParsedMarkdown, content_list: Optional[list[dict]]) -> Optional[str]:
    candidates: list[tuple[int, str]] = []

    def score_candidate(raw_text: str, base_score: int) -> None:
        cleaned = sanitize_company_name(raw_text)
        if not cleaned:
            return
        score = base_score
        if re.search(r"[\u4e00-\u9fff]", cleaned):
            score += 5
        if COMPANY_RE.search(cleaned):
            score += 3
        if len(cleaned) <= 20:
            score += 2
        if len(cleaned) > 24:
            score -= 4
        if " " not in cleaned and len(cleaned) <= 12:
            score -= 1
        if re.fullmatch(r"[A-Z][A-Z0-9 .,&/-]{3,}", cleaned):
            score -= 2
        candidates.append((score, cleaned))

    if isinstance(content_list, list):
        for item in content_list[:20]:
            text = clean_text(str(item.get("text") or ""))
            if not text:
                continue
            level = int(item.get("text_level") or 0) if isinstance(item.get("text_level"), int) else 0
            base = 10 + level
            score_candidate(text, base)
            if item.get("type") == "header":
                score_candidate(text, base - 3)
    for line in parsed.lines[:40]:
        candidate = re.sub(r"^#+\s*", "", line.strip())
        score_candidate(candidate, 6)
    first_line = first_meaningful_line(parsed.lines)
    if first_line:
        score_candidate(first_line, 4)
    if not candidates:
        return None
    candidates.sort(key=lambda item: (-item[0], len(item[1])))
    return candidates[0][1]


def infer_filename_hint(md_path: Path, result_summary: Optional[dict]) -> Optional[str]:
    if isinstance(result_summary, dict):
        for key in ("result_file", "file_name", "filename"):
            value = result_summary.get(key)
            if value:
                return str(value)
    return md_path.name


def locate_line_by_text(parsed: ParsedMarkdown, target_text: str, page_no: Optional[int] = None) -> tuple[Optional[int], Optional[int]]:
    target = compact_text(target_text)
    if not target:
        return None, None
    line_numbers: Iterable[int]
    ranges = page_ranges(parsed)
    if page_no and page_no in ranges:
        start, end = ranges[page_no]
        line_numbers = range(start, end + 1)
    else:
        line_numbers = range(1, len(parsed.lines) + 1)
    best_line = None
    for line_no in line_numbers:
        if target[:40] and target[:40] in parsed.compact_lines[line_no - 1]:
            best_line = line_no
            break
    if best_line is None:
        return None, None
    est_span = max(1, min(6, math.ceil(len(target) / 120)))
    return best_line, min(len(parsed.lines), best_line + est_span - 1)


def estimated_page_range(parsed: ParsedMarkdown, page_no: Optional[int], page_count_blocks: Optional[int]) -> Optional[tuple[int, int]]:
    if not page_no or not page_count_blocks or page_count_blocks <= 0:
        return None
    if parsed.page_line_starts:
        ranges = page_ranges(parsed)
        if page_no in ranges:
            return ranges[page_no]
    total_lines = max(1, len(parsed.lines))
    lines_per_page = max(8, math.ceil(total_lines / page_count_blocks))
    start = ((page_no - 1) * lines_per_page) + 1
    end = min(total_lines, start + lines_per_page + 8)
    return start, end


def locate_line_by_text_fast(
    parsed: ParsedMarkdown,
    target_text: str,
    page_no: Optional[int] = None,
    page_count_blocks: Optional[int] = None,
) -> tuple[Optional[int], Optional[int]]:
    target = compact_text(target_text)
    if not target:
        return None, None
    search_prefix = target[:40]
    candidates: list[tuple[int, int]] = []
    estimated = estimated_page_range(parsed, page_no, page_count_blocks)
    if estimated:
        candidates.append(estimated)
    ranges = page_ranges(parsed)
    if page_no and page_no in ranges and ranges[page_no] not in candidates:
        candidates.append(ranges[page_no])
    if not candidates:
        candidates.append((1, len(parsed.lines)))

    best_line = None
    for start, end in candidates:
        for line_no in range(start, end + 1):
            if search_prefix and search_prefix in parsed.compact_lines[line_no - 1]:
                best_line = line_no
                break
        if best_line is not None:
            break

    if best_line is None and estimated:
        start, end = estimated
        best_score = 0
        for line_no in range(start, min(end + 1, len(parsed.lines) + 1)):
            line = parsed.compact_lines[line_no - 1]
            common = len(set(search_prefix) & set(line[: max(10, len(search_prefix))]))
            if common > best_score:
                best_score = common
                best_line = line_no

    if best_line is None:
        return None, None
    est_span = max(1, min(6, math.ceil(len(target) / 120)))
    return best_line, min(len(parsed.lines), best_line + est_span - 1)


def build_document_record(source_kind: str, md_path: Path) -> tuple[DocumentRecord, ParsedMarkdown, Optional[list[dict]], Optional[list[dict]]]:
    parsed = parse_markdown(md_path)
    result_dir = md_path.parent if md_path.name == "result.md" else None
    content_list = load_json_file(result_dir / "content_list.json") if result_dir else None
    table_index = load_json_file(result_dir / "table_index.json") if result_dir else None
    middle = result_dir / "middle.json" if result_dir else None
    payload_summary = load_json_file(result_dir / "result_payload_summary.json") if result_dir else None
    page_count_blocks = None
    if isinstance(content_list, list):
        page_indices = [item.get("page_idx") for item in content_list if isinstance(item, dict) and isinstance(item.get("page_idx"), int)]
        if page_indices:
            page_count_blocks = max(page_indices) + 1
    report_year, report_type = detect_report_info(parsed.text, head_lines=parsed.lines[:60])
    company_name = infer_company_name(parsed, content_list)
    doc_id = md_path.parent.name if md_path.name == "result.md" else md_path.stem
    record = DocumentRecord(
        doc_id=doc_id,
        source_kind="structured_result" if source_kind == "structured_result" else "legacy_md",
        source_root=str(md_path.parent.parent if result_dir else md_path.parent),
        source_md_path=str(md_path),
        result_dir=str(result_dir) if result_dir else None,
        filename_hint=infer_filename_hint(md_path, payload_summary if isinstance(payload_summary, dict) else None),
        company_name=company_name,
        report_year=report_year,
        report_type=report_type,
        content_sha256=sha256_text(parsed.text),
        markdown_chars=len(parsed.text),
        markdown_lines=len(parsed.lines),
        page_count_md=max(parsed.page_line_starts) if parsed.page_line_starts else None,
        page_count_blocks=page_count_blocks,
        has_page_tags=bool(parsed.page_line_starts),
        has_content_list=isinstance(content_list, list),
        has_table_index=isinstance(table_index, list),
        has_middle_json=bool(middle and middle.exists()),
        evidence_quality="rich" if result_dir else "basic",
    )
    return record, parsed, content_list if isinstance(content_list, list) else None, table_index if isinstance(table_index, list) else None


def build_evidence_blocks(doc: DocumentRecord, parsed: ParsedMarkdown, content_list: Optional[list[dict]]) -> list[EvidenceBlockRecord]:
    if not content_list:
        return build_legacy_evidence_blocks(doc, parsed)

    records: list[EvidenceBlockRecord] = []
    for idx, item in enumerate(content_list, start=1):
        if not isinstance(item, dict):
            continue
        block_type = str(item.get("type") or "unknown")
        page_idx = item.get("page_idx") if isinstance(item.get("page_idx"), int) else None
        page_no = page_idx + 1 if page_idx is not None else None
        bbox = item.get("bbox") if isinstance(item.get("bbox"), list) and len(item.get("bbox")) == 4 else None
        if block_type == "table":
            excerpt = clean_text(str(item.get("table_body") or ""))
        elif block_type == "list":
            excerpt = clean_text(" ".join(item.get("list_items") or []))
        else:
            excerpt = clean_text(str(item.get("text") or ""))
        line_start, line_end = locate_line_by_text_fast(
            parsed,
            excerpt,
            page_no=page_no,
            page_count_blocks=doc.page_count_blocks,
        )
        heading_path = heading_for_line(parsed, line_start)
        record = EvidenceBlockRecord(
            evidence_id=f"{doc.doc_id}:block:{idx}",
            doc_id=doc.doc_id,
            anchor_level=anchor_level(page_no, bbox is not None, line_start),
            anchor_type="page_block" if page_no else "line_span",
            block_type=block_type,
            page_no=page_no,
            page_idx=page_idx,
            line_start=line_start,
            line_end=line_end,
            heading_path=heading_path,
            text_excerpt=(excerpt[:2000] if excerpt else None),
            text_sha256=sha256_text(excerpt),
            bbox_json=json_dumps(bbox) if bbox else None,
            source_ref=doc.source_md_path,
            metadata_json=json_dumps(
                {
                    "img_path": item.get("img_path"),
                    "sub_type": item.get("sub_type"),
                    "text_level": item.get("text_level"),
                    "image_caption": item.get("image_caption"),
                    "image_footnote": item.get("image_footnote"),
                    "list_items": item.get("list_items"),
                }
            ),
        )
        records.append(record)
    return records


def build_legacy_evidence_blocks(doc: DocumentRecord, parsed: ParsedMarkdown) -> list[EvidenceBlockRecord]:
    records: list[EvidenceBlockRecord] = []
    current_heading = "document"
    current_start = 1
    page_no = None
    block_index = 0

    def emit_segment(start: int, end: int, heading: str, segment_page_no: Optional[int]) -> None:
        nonlocal block_index
        if start > end:
            return
        segment_lines = parsed.lines[start - 1 : end]
        text_excerpt = clean_text("\n".join(segment_lines))
        if not text_excerpt:
            return
        block_index += 1
        records.append(
            EvidenceBlockRecord(
                evidence_id=f"{doc.doc_id}:legacy:{block_index}",
                doc_id=doc.doc_id,
                anchor_level=anchor_level(segment_page_no, False, start),
                anchor_type="heading_span" if heading != "document" else "line_span",
                block_type="legacy_heading_block" if heading != "document" else "legacy_text_block",
                page_no=segment_page_no,
                page_idx=segment_page_no - 1 if segment_page_no else None,
                line_start=start,
                line_end=end,
                heading_path=heading if heading != "document" else None,
                text_excerpt=text_excerpt[:2000],
                text_sha256=sha256_text(text_excerpt),
                source_ref=doc.source_md_path,
                metadata_json=json_dumps({"reason": "legacy_markdown_chunked"}),
            )
        )

    for idx, line in enumerate(parsed.lines, start=1):
        page_tag = PAGE_TAG_RE.match(line.strip())
        if page_tag:
            emit_segment(current_start, idx - 1, current_heading, page_no)
            page_no = int(page_tag.group(1))
            current_start = idx + 1
            continue
        match = HEADING_RE.match(line.strip())
        if match:
            emit_segment(current_start, idx - 1, current_heading, page_no)
            current_heading = match.group(2).strip()
            current_start = idx

    emit_segment(current_start, len(parsed.lines), current_heading, page_no)

    if not records:
        excerpt = "\n".join(parsed.lines[:30]).strip()
        records.append(
            EvidenceBlockRecord(
                evidence_id=f"{doc.doc_id}:document",
                doc_id=doc.doc_id,
                anchor_level="E",
                anchor_type="document",
                block_type="document",
                text_excerpt=excerpt[:2000],
                text_sha256=sha256_text(excerpt),
                source_ref=doc.source_md_path,
                metadata_json=json_dumps({"reason": "legacy_markdown_fallback"}),
            )
        )
    return records


def extract_table_htmls(parsed: ParsedMarkdown) -> list[str]:
    return [match.group(0) for match in TABLE_HTML_RE.finditer(parsed.text)]


def build_table_evidence(doc: DocumentRecord, parsed: ParsedMarkdown, table_index: Optional[list[dict]]) -> list[TableEvidenceRecord]:
    if not table_index:
        return []
    html_tables = extract_table_htmls(parsed)
    records: list[TableEvidenceRecord] = []
    for idx, item in enumerate(table_index, start=1):
        if not isinstance(item, dict):
            continue
        table_no = int(item.get("table_index") or idx)
        line_start = item.get("line") if isinstance(item.get("line"), int) else None
        page_no = item.get("pdf_page_number") if isinstance(item.get("pdf_page_number"), int) else None
        page_idx = item.get("pdf_page_index") if isinstance(item.get("pdf_page_index"), int) else (page_no - 1 if page_no else None)
        bbox = item.get("bbox") if isinstance(item.get("bbox"), list) and len(item.get("bbox")) == 4 else None
        heading_path = item.get("heading") or heading_for_line(parsed, line_start)
        preview = clean_text(str(item.get("preview") or ""))
        table_html = html_tables[table_no - 1] if 0 <= table_no - 1 < len(html_tables) else ""
        line_end = line_start
        if table_html and line_start:
            line_end = line_start + table_html.count("\n")
        records.append(
            TableEvidenceRecord(
                table_evidence_id=f"{doc.doc_id}:table:{table_no}",
                doc_id=doc.doc_id,
                table_index=table_no,
                anchor_level=anchor_level(page_no, bbox is not None, line_start),
                page_no=page_no,
                page_idx=page_idx,
                line_start=line_start,
                line_end=line_end,
                heading_path=heading_path,
                matched_financial_names_json=json_dumps(item.get("matched_financial_names") or []),
                bbox_json=json_dumps(bbox) if bbox else None,
                source_image_path=item.get("source_image_path"),
                source_ref=doc.source_md_path,
                preview=preview[:4000] if preview else None,
                preview_sha256=sha256_text(preview),
                metadata_json=json_dumps(
                    {
                        "rows": item.get("rows"),
                        "cells": item.get("cells"),
                        "numeric_ratio": item.get("numeric_ratio"),
                        "empty_ratio": item.get("empty_ratio"),
                        "source_caption": item.get("source_caption"),
                        "source_footnote": item.get("source_footnote"),
                        "suspect_reasons": item.get("suspect_reasons"),
                    }
                ),
            )
        )
    return records
