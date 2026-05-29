from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Iterable, Optional

import orjson

PAGE_TAG_RE = re.compile(r"^\[PDF_PAGE:\s*(\d+)\]\s*$")
REPORT_YEAR_RE = re.compile(
    r"(20\d{2})\s*年?\s*(年度报告|年报|半年度报告|第一季度报告|第三季度报告|季度报告|报告摘要|摘要)"
)
REPORT_TYPE_ONLY_RE = re.compile(r"(年度报告|年报|半年度报告|第一季度报告|第三季度报告|季度报告|报告摘要|摘要)")
YEAR_ONLY_RE = re.compile(r"\b(20\d{2})\b")
REPORT_PHRASE_RE = re.compile(r"(20\d{2}\s*年?\s*)?(年度报告|年报|半年度报告|第一季度报告|第三季度报告|季度报告|报告摘要|摘要|年度报告全文)")
STOCK_CODE_RE = re.compile(r"^(证券代码|股票代码|证券简称|公告编号)[:：]")
FULL_COMPANY_ENTITY_RE = re.compile(
    r"([\u4e00-\u9fffA-Za-z0-9·（）()\-]+?(?:集团股份有限公司|银行股份有限公司|证券股份有限公司|保险股份有限公司|股份有限公司|有限责任公司|有限公司))"
)
SHORT_COMPANY_ENTITY_RE = re.compile(
    r"([\u4e00-\u9fffA-Za-z0-9·（）()\-]{2,12}?(?:集团|银行|证券|保险))$"
)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def compact_text(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = text.replace("\u3000", " ")
    return re.sub(r"\s+", "", text).strip()


def clean_text(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = text.replace("\u3000", " ")
    return re.sub(r"\s+", " ", text).strip()


def json_dumps(payload: object) -> str:
    return orjson.dumps(payload, option=orjson.OPT_SORT_KEYS).decode("utf-8")


def load_json_file(path: Path):
    if not path.exists():
        return None
    raw = path.read_text(encoding="utf-8")
    if not raw.strip():
        return None
    data = json.loads(raw)
    if isinstance(data, str):
        data = json.loads(data)
    return data


def sanitize_company_name(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    cleaned = clean_text(text)
    cleaned = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", cleaned)
    cleaned = re.sub(r"^#+\s*", "", cleaned)
    if STOCK_CODE_RE.match(cleaned):
        return None
    if cleaned.startswith("公司 "):
        return None
    if any(token in cleaned for token in ["指", "通过", "推进", "关于", "信息披露", "报告期", "风险", "业务", "媒体名称及网址"]):
        return None
    cleaned = REPORT_PHRASE_RE.sub("", cleaned).strip(" -:_：()（）[]【】")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return None
    # 过滤代词性公司名（在清洗后过滤，防止 '本集团：' 经过 strip 后变成 '本集团'）
    if cleaned in ("本集团", "本公司", "本行", "本企业", "本集团及其子公司", "本集团及子公司"):
        return None
    entity_match = FULL_COMPANY_ENTITY_RE.search(cleaned)
    if entity_match:
        cleaned = entity_match.group(1).strip()
    else:
        short_match = SHORT_COMPANY_ENTITY_RE.search(cleaned)
        if short_match:
            cleaned = short_match.group(1).strip()
    # short_match 后可能还原出代词，再次过滤
    if cleaned in ("本集团", "本公司", "本行", "本企业"):
        return None
    if len(cleaned) > 40:
        return None
    if any(mark in cleaned for mark in [".", "；", "，", ",", "："]):
        return None
    if sum(ch.isdigit() for ch in cleaned) >= 4:
        return None
    return cleaned


def detect_report_info(text: str, head_lines: Optional[list[str]] = None) -> tuple[Optional[int], Optional[str]]:
    match = REPORT_YEAR_RE.search(text[:10000])
    if not match:
        lines = head_lines or []
        head_text = " ".join(clean_text(line) for line in lines[:40] if clean_text(line))
        year_match = YEAR_ONLY_RE.search(head_text)
        type_match = REPORT_TYPE_ONLY_RE.search(head_text)
        year = int(year_match.group(1)) if year_match else None
        report_type = type_match.group(1) if type_match else None
        return year, report_type
    return int(match.group(1)), match.group(2)


def first_meaningful_line(lines: Iterable[str]) -> Optional[str]:
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if PAGE_TAG_RE.match(stripped):
            continue
        return stripped
    return None
