import os
import re
import json
import hashlib
from pathlib import Path
from decimal import Decimal, InvalidOperation

import psycopg2
from psycopg2.extras import Json
from bs4 import BeautifulSoup


# ============================================================
# 1. 配置区
# ============================================================


INPUT_DIR = Path(r"E:\工作\竞赛\2025财报\2025财报") #替换为解析后md文件存放路径

PG_CONFIG = {
    "host": os.getenv("PGHOST", "127.0.0.1"),
    "port": int(os.getenv("PGPORT", "5432")),
    "dbname": os.getenv("PGDATABASE", "ai_platform"),
    "user": os.getenv("PGUSER", "dgx"),
    "password": os.getenv("PGPASSWORD", ""),
}


SCHEMA_NAME = "ai_platform"
TABLE_NAME = "annual_report_top10_shareholders"
FULL_TABLE_NAME = f"{SCHEMA_NAME}.{TABLE_NAME}"

SUPPORTED_SUFFIXES = {
    ".md",
    ".txt",
    ".html",
    ".htm",
    ".pdf",
    ".docx",
}


# ============================================================
# 2. 建表 SQL
# ============================================================

CREATE_TABLE_SQL = f"""
-- 创建业务 schema
CREATE SCHEMA IF NOT EXISTS {SCHEMA_NAME};

-- 创建前十大股东信息表
CREATE TABLE IF NOT EXISTS {FULL_TABLE_NAME} (
    id                      BIGSERIAL PRIMARY KEY,          -- 主键，自增ID

    report_year             SMALLINT,                       -- 报告年度，例如2025
    company_name            TEXT NOT NULL,                  -- 公司名称，通常从年报标题、文件名或正文中识别
    stock_code              VARCHAR(16),                    -- 股票代码，例如002594、300059、601138等
    stock_name              TEXT,                           -- 股票简称，例如比亚迪、东方财富、工业富联等
    report_file             TEXT NOT NULL,                  -- 来源财报文件名，用于追溯数据来源

    shareholder_rank        INT NOT NULL CHECK (
                                shareholder_rank BETWEEN 1 AND 10
                            ),                              -- 股东排名，取值范围为1至10
    shareholder_name        TEXT NOT NULL,                  -- 股东名称，即前十大股东中的股东名称
    shareholder_nature      TEXT,                           -- 股东性质或股东类别
    share_class             TEXT,                           -- 股份种类或股份类别

    shares_held             NUMERIC(24, 2),                 -- 持股数量，单位通常为股
    shareholding_ratio      NUMERIC(10, 4),                 -- 持股比例，单位为百分比数值，例如12.34表示12.34%
    restricted_shares       NUMERIC(24, 2),                 -- 持有有限售条件股份数量
    unrestricted_shares     NUMERIC(24, 2),                 -- 持有无限售条件股份数量
    pledged_shares          NUMERIC(24, 2),                 -- 质押股份数量
    frozen_shares           NUMERIC(24, 2),                 -- 冻结股份数量
    marked_shares           NUMERIC(24, 2),                 -- 标记股份数量

    change_amount           NUMERIC(24, 2),                 -- 报告期内持股增减变动数量
    change_reason           TEXT,                           -- 持股增减变动原因
    acting_in_concert       TEXT,                           -- 一致行动关系或关联关系说明
    is_controller           BOOLEAN,                        -- 是否为控股股东

    raw_columns             JSONB,                          -- 原始表格行字段，JSONB格式保存
    raw_row_text            TEXT,                           -- 原始行文本

    record_hash             VARCHAR(64) NOT NULL UNIQUE,    -- 记录唯一哈希值，用于去重和幂等写入
    extracted_at            TIMESTAMPTZ DEFAULT NOW(),      -- 数据首次抽取入库时间
    updated_at              TIMESTAMPTZ DEFAULT NOW()       -- 数据最近一次更新时间
);

-- 创建索引：公司名称 + 报告年度
CREATE INDEX IF NOT EXISTS idx_top10_shareholders_company_year
ON {FULL_TABLE_NAME}(company_name, report_year);

-- 创建索引：股票代码 + 报告年度
CREATE INDEX IF NOT EXISTS idx_top10_shareholders_stock_code_year
ON {FULL_TABLE_NAME}(stock_code, report_year);

-- 创建索引：股东名称
CREATE INDEX IF NOT EXISTS idx_top10_shareholders_name
ON {FULL_TABLE_NAME}(shareholder_name);
"""


UPSERT_SQL = f"""
INSERT INTO {FULL_TABLE_NAME} (
    report_year,
    company_name,
    stock_code,
    stock_name,
    report_file,

    shareholder_rank,
    shareholder_name,
    shareholder_nature,
    share_class,

    shares_held,
    shareholding_ratio,
    restricted_shares,
    unrestricted_shares,
    pledged_shares,
    frozen_shares,
    marked_shares,

    change_amount,
    change_reason,
    acting_in_concert,
    is_controller,

    raw_columns,
    raw_row_text,
    record_hash
)
VALUES (
    %(report_year)s,
    %(company_name)s,
    %(stock_code)s,
    %(stock_name)s,
    %(report_file)s,

    %(shareholder_rank)s,
    %(shareholder_name)s,
    %(shareholder_nature)s,
    %(share_class)s,

    %(shares_held)s,
    %(shareholding_ratio)s,
    %(restricted_shares)s,
    %(unrestricted_shares)s,
    %(pledged_shares)s,
    %(frozen_shares)s,
    %(marked_shares)s,

    %(change_amount)s,
    %(change_reason)s,
    %(acting_in_concert)s,
    %(is_controller)s,

    %(raw_columns)s,
    %(raw_row_text)s,
    %(record_hash)s
)
ON CONFLICT (record_hash)
DO UPDATE SET
    shareholder_nature = EXCLUDED.shareholder_nature,
    share_class = EXCLUDED.share_class,
    shares_held = EXCLUDED.shares_held,
    shareholding_ratio = EXCLUDED.shareholding_ratio,
    restricted_shares = EXCLUDED.restricted_shares,
    unrestricted_shares = EXCLUDED.unrestricted_shares,
    pledged_shares = EXCLUDED.pledged_shares,
    frozen_shares = EXCLUDED.frozen_shares,
    marked_shares = EXCLUDED.marked_shares,
    change_amount = EXCLUDED.change_amount,
    change_reason = EXCLUDED.change_reason,
    acting_in_concert = EXCLUDED.acting_in_concert,
    is_controller = EXCLUDED.is_controller,
    raw_columns = EXCLUDED.raw_columns,
    raw_row_text = EXCLUDED.raw_row_text,
    updated_at = NOW();
"""


# ============================================================
# 3. 通用工具函数
# ============================================================

def clean_text(s):
    if s is None:
        return None

    s = str(s)
    s = s.replace("\u3000", " ")
    s = s.replace("\xa0", " ")
    s = s.replace("\r", " ")
    s = s.replace("\n", " ")
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def strip_html_tags(text):
    if not text:
        return ""

    soup = BeautifulSoup(text, "html.parser")
    return soup.get_text(" ", strip=True)


def normalize_text(s):
    s = clean_text(s) or ""
    s = strip_html_tags(s)
    s = clean_text(s) or ""
    return s


def normalize_header(s):
    s = normalize_text(s)
    s = s.replace(" ", "")
    s = s.replace("（", "(").replace("）", ")")
    return s


def parse_decimal(value):
    if value is None:
        return None

    raw = normalize_text(value)

    if not raw:
        return None

    if raw in {"-", "--", "—", "无", "不适用", "N/A", "nan", "None", "未知"}:
        return None

    multiplier = Decimal("1")

    if "亿" in raw:
        multiplier = Decimal("100000000")
    elif "万" in raw:
        multiplier = Decimal("10000")

    negative = False

    if raw.startswith("(") and raw.endswith(")"):
        negative = True

    s = raw.replace(",", "")
    s = s.replace("%", "")
    s = s.replace("股", "")
    s = s.replace("元", "")
    s = s.replace("万", "")
    s = s.replace("亿", "")
    s = s.replace("(", "")
    s = s.replace(")", "")

    s = re.sub(r"[^0-9.\-]", "", s)

    if not s or s in {"-", ".", "-."}:
        return None

    try:
        num = Decimal(s) * multiplier
        if negative:
            num = -num
        return num
    except InvalidOperation:
        return None


def parse_percent(value):
    return parse_decimal(value)


def to_int(value):
    num = parse_decimal(value)

    if num is None:
        return None

    try:
        return int(num)
    except Exception:
        return None


def make_record_hash(row):
    key = "|".join([
        str(row.get("report_year") or ""),
        str(row.get("company_name") or ""),
        str(row.get("stock_code") or ""),
        str(row.get("report_file") or ""),
        str(row.get("shareholder_rank") or ""),
        str(row.get("shareholder_name") or ""),
    ])

    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def unique_headers(headers):
    result = []
    counter = {}

    for i, h in enumerate(headers):
        h = normalize_header(h)

        if not h:
            h = f"col_{i + 1}"

        if h in counter:
            counter[h] += 1
            h2 = f"{h}_{counter[h]}"
        else:
            counter[h] = 1
            h2 = h

        result.append(h2)

    return result


# ============================================================
# 4. 文件读取与元数据识别
# ============================================================

def read_text_file(path: Path):
    for enc in ["utf-8-sig", "utf-8", "gb18030", "gbk"]:
        try:
            return path.read_text(encoding=enc, errors="ignore")
        except Exception:
            pass

    return ""


def read_pdf_text(path: Path):
    try:
        import pdfplumber
    except ImportError:
        print("[WARN] 未安装 pdfplumber，跳过 PDF：", path.name)
        return ""

    texts = []

    try:
        with pdfplumber.open(str(path)) as pdf:
            for page in pdf.pages:
                texts.append(page.extract_text() or "")
    except Exception as e:
        print(f"[WARN] PDF读取失败：{path.name}，原因：{e}")

    return "\n".join(texts)


def read_docx_text(path: Path):
    try:
        from docx import Document
    except ImportError:
        print("[WARN] 未安装 python-docx，跳过 DOCX：", path.name)
        return ""

    try:
        doc = Document(str(path))
        parts = []

        for p in doc.paragraphs:
            parts.append(p.text)

        for table in doc.tables:
            for row in table.rows:
                parts.append(" | ".join(cell.text for cell in row.cells))

        return "\n".join(parts)

    except Exception as e:
        print(f"[WARN] DOCX读取失败：{path.name}，原因：{e}")
        return ""


def read_file_text(path: Path):
    suffix = path.suffix.lower()

    if suffix in {".md", ".txt", ".html", ".htm"}:
        return read_text_file(path)

    if suffix == ".pdf":
        return read_pdf_text(path)

    if suffix == ".docx":
        return read_docx_text(path)

    return ""


def infer_metadata(path: Path, text: str):
    filename = path.name
    stem = path.stem

    plain_text = strip_html_tags(text)

    year = None
    m = re.search(r"(20\d{2})\s*年", filename)

    if not m:
        m = re.search(r"(20\d{2})\s*年", plain_text[:10000])

    if m:
        year = int(m.group(1))

    stock_code = None

    stock_patterns = [
        r"股票代码[：:\s]*([0-9]{6})",
        r"证券代码[：:\s]*([0-9]{6})",
        r"\b([0-9]{6})\b",
    ]

    for p in stock_patterns:
        m = re.search(p, plain_text[:15000])
        if m:
            stock_code = m.group(1)
            break

    stock_name = None

    m = re.search(r"股票简称[：:\s]*([A-Za-z0-9\u4e00-\u9fa5（）()]+)", plain_text[:15000])

    if m:
        stock_name = clean_text(m.group(1))

    company_name = stem

    if "：" in stem:
        company_name = stem.split("：", 1)[0]
    elif ":" in stem:
        company_name = stem.split(":", 1)[0]
    else:
        m = re.search(r"([A-Za-z0-9\u4e00-\u9fa5（）()]+股份有限公司)", plain_text[:10000])
        if m:
            company_name = clean_text(m.group(1))

    return {
        "report_year": year,
        "company_name": clean_text(company_name) or stem,
        "stock_code": stock_code,
        "stock_name": stock_name,
        "report_file": filename,
    }


# ============================================================
# 5. 调试关键词检查
# ============================================================

def debug_keyword_check(text, filename):
    plain = strip_html_tags(text)

    keywords = [
        "前十名股东",
        "前10名股东",
        "前十名普通股股东",
        "前10名普通股股东",
        "股东总数及前",
        "股东名称",
        "持股比例",
        "期末持股数量",
    ]

    hit = [kw for kw in keywords if kw in plain]

    if hit:
        print(f"[DEBUG] {filename} 命中关键词：{hit}")
    else:
        print(f"[DEBUG] {filename} 未命中前十大股东关键词")


# ============================================================
# 6. HTML 表格解析
# ============================================================

def html_table_to_grid(table_tag):
    """
    将 HTML table 转成二维矩阵，处理 rowspan / colspan。
    """
    grid = []
    spans = {}

    rows = table_tag.find_all("tr")

    for r_idx, tr in enumerate(rows):
        row = []
        c_idx = 0

        while (r_idx, c_idx) in spans:
            row.append(spans[(r_idx, c_idx)])
            c_idx += 1

        cells = tr.find_all(["td", "th"])

        for cell in cells:
            while (r_idx, c_idx) in spans:
                row.append(spans[(r_idx, c_idx)])
                c_idx += 1

            text = cell.get_text(" ", strip=True)
            text = clean_text(text) or ""

            rowspan = int(cell.get("rowspan", 1) or 1)
            colspan = int(cell.get("colspan", 1) or 1)

            for dc in range(colspan):
                row.append(text)

                if rowspan > 1:
                    for dr in range(1, rowspan):
                        spans[(r_idx + dr, c_idx + dc)] = text

            c_idx += colspan

        grid.append(row)

    max_len = max((len(r) for r in grid), default=0)

    normalized = []

    for r in grid:
        if len(r) < max_len:
            r = r + [""] * (max_len - len(r))
        normalized.append(r)

    return normalized


def find_html_table_context(text, table_html):
    idx = text.find(table_html)

    if idx < 0:
        return ""

    before = text[:idx]
    before_plain = strip_html_tags(before)
    lines = before_plain.splitlines()

    return "\n".join(lines[-12:])


def merge_header_rows(header_rows):
    if not header_rows:
        return []

    max_len = max(len(r) for r in header_rows)
    headers = []

    for col in range(max_len):
        parts = []

        for row in header_rows:
            if col < len(row):
                val = normalize_header(row[col])
                if val and val not in parts:
                    parts.append(val)

        headers.append("_".join(parts))

    return headers


def is_probable_data_row(row):
    """
    判断是否像股东数据行。
    """
    row_text = " ".join(normalize_text(x) for x in row)
    row_norm = normalize_header(row_text)

    if not row_norm:
        return False

    reject_words = [
        "股东名称",
        "股东信息",
        "前十名",
        "前10名",
        "持股比例",
        "期末持股数量",
        "股份状态",
        "数量",
        "说明",
    ]

    # 表头行通常不作为数据行
    if any(w in row_norm for w in reject_words) and not re.search(r"\d{1,3}(,\d{3})+", row_text):
        return False

    # 需要有较大的持股数量或比例
    has_big_number = bool(re.search(r"\d{1,3}(,\d{3})+", row_text)) or bool(re.search(r"\d{6,}", row_text))
    has_ratio = bool(re.search(r"\d+(\.\d+)?\s*%?", row_text))

    # 股东名称通常在第一列，不能是纯数字
    first = normalize_text(row[0]) if row else ""

    if not first:
        return False

    if re.fullmatch(r"\d+", first):
        return False

    if has_big_number and has_ratio:
        return True

    return False


def extract_html_tables(text: str):
    """
    专门解析 Markdown 中嵌入的 HTML table。
    """
    soup = BeautifulSoup(text, "html.parser")
    tables = []

    for table in soup.find_all("table"):
        table_html = str(table)
        grid = html_table_to_grid(table)

        if len(grid) < 2:
            continue

        context = find_html_table_context(text, table_html)

        # 找第一行数据行位置
        data_start = None

        for idx, row in enumerate(grid):
            if is_probable_data_row(row):
                data_start = idx
                break

        if data_start is None:
            continue

        header_rows = grid[:data_start]
        data_rows = grid[data_start:]

        headers = merge_header_rows(header_rows)

        if not headers:
            continue

        tables.append({
            "headers": headers,
            "rows": data_rows,
            "context": context,
            "source": "html_table",
        })

    return tables


# ============================================================
# 7. Markdown 表格解析
# ============================================================

def split_markdown_row(line):
    line = line.strip()

    if line.startswith("|"):
        line = line[1:]

    if line.endswith("|"):
        line = line[:-1]

    return [normalize_text(x) for x in line.split("|")]


def extract_markdown_tables(text: str):
    lines = text.splitlines()
    tables = []
    i = 0

    while i < len(lines):
        line = lines[i].strip()

        if "|" not in line:
            i += 1
            continue

        # 避免 HTML table 被 markdown 逻辑吞掉
        if "<td" in line.lower() or "<tr" in line.lower() or "<table" in line.lower():
            i += 1
            continue

        block = []
        start = i

        while i < len(lines) and "|" in lines[i]:
            current = lines[i].strip()

            if current:
                block.append(current)

            i += 1

        if len(block) < 2:
            continue

        sep_idx = None

        for idx, row in enumerate(block[:5]):
            temp = row.replace("|", "").replace(":", "").replace("-", "").replace(" ", "")
            if temp == "":
                sep_idx = idx
                break

        if sep_idx is not None and sep_idx > 0:
            headers = split_markdown_row(block[sep_idx - 1])
            data_rows = [split_markdown_row(x) for x in block[sep_idx + 1:]]
        else:
            headers = split_markdown_row(block[0])
            data_rows = [split_markdown_row(x) for x in block[1:]]

        context = "\n".join(lines[max(0, start - 12):start])

        tables.append({
            "headers": headers,
            "rows": data_rows,
            "context": context,
            "source": "markdown_table",
        })

    return tables


# ============================================================
# 8. DOCX / PDF 表格解析，简化版
# ============================================================

def extract_pdf_tables(path: Path):
    try:
        import pdfplumber
    except ImportError:
        return []

    result = []

    try:
        with pdfplumber.open(str(path)) as pdf:
            for page_no, page in enumerate(pdf.pages, start=1):
                page_text = page.extract_text() or ""
                page_tables = page.extract_tables() or []

                for t in page_tables:
                    if not t or len(t) < 2:
                        continue

                    rows = [[normalize_text(c) for c in row] for row in t]

                    data_start = None

                    for idx, row in enumerate(rows):
                        if is_probable_data_row(row):
                            data_start = idx
                            break

                    if data_start is None:
                        continue

                    headers = merge_header_rows(rows[:data_start])
                    data_rows = rows[data_start:]

                    result.append({
                        "headers": headers,
                        "rows": data_rows,
                        "context": page_text[:1500] + f"\npage={page_no}",
                        "source": "pdf_table",
                    })

    except Exception as e:
        print(f"[WARN] PDF表格抽取失败：{path.name}，原因：{e}")

    return result


def extract_docx_tables(path: Path):
    try:
        from docx import Document
    except ImportError:
        return []

    result = []

    try:
        doc = Document(str(path))

        for table in doc.tables:
            rows = []

            for row in table.rows:
                rows.append([normalize_text(cell.text) for cell in row.cells])

            if len(rows) < 2:
                continue

            data_start = None

            for idx, row in enumerate(rows):
                if is_probable_data_row(row):
                    data_start = idx
                    break

            if data_start is None:
                continue

            headers = merge_header_rows(rows[:data_start])
            data_rows = rows[data_start:]

            result.append({
                "headers": headers,
                "rows": data_rows,
                "context": "",
                "source": "docx_table",
            })

    except Exception as e:
        print(f"[WARN] DOCX表格抽取失败：{path.name}，原因：{e}")

    return result


def extract_tables_from_file(path: Path, text: str):
    suffix = path.suffix.lower()

    tables = []

    if suffix in {".md", ".txt", ".html", ".htm"}:
        html_tables = extract_html_tables(text)
        md_tables = extract_markdown_tables(text)

        print(
            f"[DEBUG] {path.name} HTML表格数量：{len(html_tables)}，"
            f"Markdown表格数量：{len(md_tables)}"
        )

        tables.extend(html_tables)
        tables.extend(md_tables)

    elif suffix == ".pdf":
        pdf_tables = extract_pdf_tables(path)
        print(f"[DEBUG] {path.name} PDF表格数量：{len(pdf_tables)}")
        tables.extend(pdf_tables)

    elif suffix == ".docx":
        docx_tables = extract_docx_tables(path)
        print(f"[DEBUG] {path.name} DOCX表格数量：{len(docx_tables)}")
        tables.extend(docx_tables)

    return tables


# ============================================================
# 9. 表格筛选和字段映射
# ============================================================

def is_excluded_table(headers, context):
    header_text = "".join(normalize_header(h) for h in headers)
    context_text = normalize_header(context)
    combined = header_text + context_text

    exclude_keywords = [
        "前五名供应商",
        "供应商名称",
        "采购额",
        "年度采购总额",
        "前五名客户",
        "客户名称",
        "销售额",
        "年度销售总额",
        "贸易业务收入",
        "控股股东名称",
        "实际控制人",
        "法定代表人",
        "单位负责人",
        "组织机构代码",
        "主要经营业务",
        "有限售条件股东名称",
        "有限售条件股份可上市交易情况",
        "前十名无限售条件股东",
        "前10名无限售条件股东",
        "前十名无限售流通股东",
        "前10名无限售流通股东",
        "优先股股东",
        "债券持有人",
        "权益性质",
        "好仓",
        "淡仓",
    ]

    return any(k in combined for k in exclude_keywords)


def table_score(headers, context):
    header_text = "".join(normalize_header(h) for h in headers)
    context_text = normalize_header(context)
    combined = header_text + context_text

    if is_excluded_table(headers, context):
        return -999

    score = 0

    strong_context_keywords = [
        "前十名股东",
        "前10名股东",
        "前十名普通股股东",
        "前10名普通股股东",
        "股东总数及前十名股东",
        "股东总数及前10名股东",
        "普通股股东持股情况",
    ]

    if any(k in combined for k in strong_context_keywords):
        score += 20

    if "股东名称" in header_text or "股东名称(全称)" in header_text:
        score += 10

    if "股东性质" in header_text or "股东类别" in header_text:
        score += 5

    if "期末持股数量" in header_text:
        score += 8
    elif "持股数量" in header_text or "持股数" in header_text:
        score += 6

    if "比例(%)" in header_text or "持股比例" in header_text or "比例" in header_text:
        score += 6

    if "报告期内增减" in header_text:
        score += 3

    # 必须像股东表
    if "股东" not in combined:
        return -999

    # 如果没有上下文强关键词，但表头非常标准，也允许
    has_standard_header = (
        ("股东名称" in header_text or "股东名称(全称)" in header_text)
        and ("期末持股数量" in header_text or "持股数量" in header_text)
        and ("比例" in header_text or "持股比例" in header_text)
    )

    if not any(k in combined for k in strong_context_keywords) and not has_standard_header:
        return -999

    return score


def pick_value(row_dict, include_keywords, exclude_keywords=None):
    exclude_keywords = exclude_keywords or []

    for h, v in row_dict.items():
        hn = normalize_header(h)

        if any(k in hn for k in include_keywords) and not any(k in hn for k in exclude_keywords):
            val = normalize_text(v)

            if val:
                return val

    return None


def is_invalid_shareholder_name(name):
    if not name:
        return True

    name = normalize_text(name)
    name_norm = normalize_header(name)

    if len(name) < 2:
        return True

    if len(name) > 120:
        return True

    bad_fragments = [
        "<table",
        "</td>",
        "<tr",
        "报告期内公司贸易业务收入",
        "前五名供应商",
        "供应商名称",
        "前五名客户",
        "客户名称",
        "采购金额",
        "采购额",
        "销售额",
        "控股股东名称",
        "控股股东报告期内",
        "实际控制人",
        "组织机构代码",
        "法定代表人",
        "单位负责人",
        "主要经营业务",
        "注1",
        "注2",
        "注3",
        "注：",
        "注:",
        "上述股东",
        "关联关系",
        "一致行动",
        "融资融券",
        "情况说明",
        "报告期内，无持股",
        "本公司回购专用证券账户",
        "截至报告期末",
    ]

    if any(x in name for x in bad_fragments):
        return True

    bad_norm_fragments = [
        "股东名称",
        "股东信息",
        "持股",
        "比例",
        "数量",
        "合计",
        "总计",
    ]

    if name_norm in bad_norm_fragments:
        return True

    if re.fullmatch(r"\d+", name_norm):
        return True

    return False


def row_to_record(row_dict, auto_rank, metadata):
    shareholder_name = pick_value(
        row_dict,
        include_keywords=[
            "股东名称(全称)",
            "股东名称",
            "普通股股东名称",
            "股东全称",
            "名称",
        ],
        exclude_keywords=[
            "有限售条件股东名称",
            "供应商名称",
            "客户名称",
            "控股股东名称",
            "实际控制人",
        ],
    )

    values = [normalize_text(v) for v in row_dict.values()]

    if not shareholder_name and values:
        first = values[0]

        if first and re.fullmatch(r"\d+", first) and len(values) >= 2:
            shareholder_name = values[1]
        else:
            shareholder_name = first

    if is_invalid_shareholder_name(shareholder_name):
        return None

    rank_raw = pick_value(row_dict, ["序号", "排名", "名次"])
    rank = to_int(rank_raw) or auto_rank

    if rank < 1 or rank > 10:
        return None

    shareholder_nature = pick_value(
        row_dict,
        include_keywords=["股东性质", "股东类别", "性质"],
        exclude_keywords=["权益性质"],
    )

    share_class = pick_value(row_dict, ["股份种类", "股份类别", "股票种类"])

    shares_held_raw = pick_value(
        row_dict,
        include_keywords=[
            "期末持股数量",
            "持股数量",
            "持股数",
            "报告期末持股数量",
            "持有股份数量",
        ],
        exclude_keywords=[
            "有限售",
            "无限售",
            "质押",
            "冻结",
            "标记",
            "可上市交易",
            "新增",
        ],
    )

    ratio_raw = pick_value(
        row_dict,
        include_keywords=["持股比例", "比例(%)", "比例"],
        exclude_keywords=[
            "采购",
            "销售",
            "权益占",
            "年度采购",
            "年度销售",
        ],
    )

    restricted_raw = pick_value(
        row_dict,
        include_keywords=["持有有限售条件股份数量", "有限售条件股份数量", "限售股份"],
        exclude_keywords=["无限售", "可上市交易", "新增"],
    )

    unrestricted_raw = pick_value(
        row_dict,
        include_keywords=["无限售条件股份数量", "无限售股份"],
    )

    pledged_raw = pick_value(
        row_dict,
        include_keywords=["质押_数量", "质押数量", "质押、标记或冻结情况_数量"],
    )

    frozen_raw = pick_value(
        row_dict,
        include_keywords=["冻结_数量", "冻结数量"],
    )

    marked_raw = pick_value(
        row_dict,
        include_keywords=["标记_数量", "标记数量"],
    )

    change_raw = pick_value(row_dict, ["报告期内增减", "增减", "变动"])
    change_reason = pick_value(row_dict, ["变动原因", "增减原因", "原因"])
    acting_in_concert = pick_value(row_dict, ["一致行动", "关联关系"])

    shares_held = parse_decimal(shares_held_raw)
    ratio = parse_percent(ratio_raw)

    # 核心强校验：前十大股东至少要有持股数量或持股比例
    if shares_held is None and ratio is None:
        return None

    # 再次过滤明显异常：只有一句说明文字 + 一个百分比，不入库
    if shares_held is None and ratio is not None and len(shareholder_name) > 50:
        return None

    raw_row_text = json.dumps(row_dict, ensure_ascii=False)

    record = {
        **metadata,

        "shareholder_rank": rank,
        "shareholder_name": shareholder_name,
        "shareholder_nature": shareholder_nature,
        "share_class": share_class,

        "shares_held": shares_held,
        "shareholding_ratio": ratio,
        "restricted_shares": parse_decimal(restricted_raw),
        "unrestricted_shares": parse_decimal(unrestricted_raw),
        "pledged_shares": parse_decimal(pledged_raw),
        "frozen_shares": parse_decimal(frozen_raw),
        "marked_shares": parse_decimal(marked_raw),

        "change_amount": parse_decimal(change_raw),
        "change_reason": change_reason,
        "acting_in_concert": acting_in_concert,
        "is_controller": None,

        "raw_columns": Json(row_dict),
        "raw_row_text": raw_row_text,
    }

    record["record_hash"] = make_record_hash(record)

    return record


def parse_shareholder_tables(tables, metadata):
    scored = []

    for idx, t in enumerate(tables):
        headers = t.get("headers", [])
        context = t.get("context", "")
        source = t.get("source", "unknown")

        score = table_score(headers, context)
        header_preview = " | ".join([normalize_text(h) for h in headers[:10]])

        print(
            f"[DEBUG] 候选表 {idx + 1}，source={source}，"
            f"score={score}，headers={header_preview}"
        )

        if score > 0:
            scored.append((score, idx, t))

    if not scored:
        return []

    scored.sort(key=lambda x: x[0], reverse=True)

    records = []
    seen = set()

    for score, idx, table in scored:
        headers = unique_headers(table.get("headers", []))
        rows = table.get("rows", [])

        auto_rank = len(records) + 1

        for row in rows:
            row = [normalize_text(x) for x in row]

            if len(row) < len(headers):
                row = row + [""] * (len(headers) - len(row))
            elif len(row) > len(headers):
                row = row[:len(headers)]

            row_dict = dict(zip(headers, row))

            record = row_to_record(row_dict, auto_rank, metadata)

            if not record:
                continue

            key = (
                record.get("company_name"),
                record.get("report_year"),
                record.get("shareholder_name"),
            )

            if key in seen:
                continue

            seen.add(key)
            records.append(record)
            auto_rank += 1

            if len(records) >= 10:
                break

        if len(records) >= 10:
            break

    return records[:10]


# ============================================================
# 10. 数据库写入
# ============================================================

def get_conn():
    return psycopg2.connect(**PG_CONFIG)


def init_db(conn):
    with conn.cursor() as cur:
        cur.execute(CREATE_TABLE_SQL)

    conn.commit()


def save_records(conn, records):
    if not records:
        return 0

    with conn.cursor() as cur:
        for r in records:
            cur.execute(UPSERT_SQL, r)

    conn.commit()

    return len(records)


# ============================================================
# 11. 主流程
# ============================================================

def process_file(path: Path, conn):
    print(f"[INFO] 处理文件：{path.name}")

    text = read_file_text(path)

    if not text:
        print(f"[WARN] 文件为空或读取失败：{path.name}")
        return 0

    metadata = infer_metadata(path, text)

    debug_keyword_check(text, path.name)

    tables = extract_tables_from_file(path, text)

    if not tables:
        print(f"[WARN] 未抽取到任何候选表：{path.name}")
        return 0

    records = parse_shareholder_tables(tables, metadata)

    if not records:
        print(f"[WARN] 未识别到有效前十大股东记录：{path.name}")
        return 0

    n = save_records(conn, records)

    print(f"[OK] 写入/更新 {n} 条：{path.name}")

    return n


def main():
    if not INPUT_DIR.exists():
        raise FileNotFoundError(f"目录不存在：{INPUT_DIR}")

    files = [
        p for p in INPUT_DIR.rglob("*")
        if p.is_file() and p.suffix.lower() in SUPPORTED_SUFFIXES
    ]

    print(f"[INFO] 待处理文件数量：{len(files)}")

    total = 0

    with get_conn() as conn:
        init_db(conn)

        for path in files:
            try:
                total += process_file(path, conn)
            except Exception as e:
                conn.rollback()
                print(f"[ERROR] 文件处理失败：{path.name}，原因：{e}")

    print(f"[DONE] 全部完成，共写入/更新 {total} 条记录。")


if __name__ == "__main__":
    main()
