# Wiki Naming Contract

本规则定义从财报下载、PDF 重命名、pdf2md 解析、wiki 存档、语义层、Obsidian 到 PostgreSQL 的统一命名与证据链契约。存档基准样本为 `companies/000333-美的集团/`。

## 下载 PDF

下载后的 PDF 文件名是报告实例来源契约：

```text
<公司简称>_<市场>_<股票代码>_<报告截止日>_<报告类型>_<公告日期>_<来源>_<hash>.pdf
```

示例：

```text
上汽集团_CN_600104_2025-12-31_年报_2026-04-01_manual_180a0748.pdf
```

可从文件名解析：

- `company_short_name`: 上汽集团
- `market`: CN
- `stock_code`: 600104
- `report_end`: 2025-12-31
- `report_type`: 年报
- `published_at`: 2026-04-01
- `source_id`: manual
- `url_hash`: 180a0748

## 公司主体

公司主体身份只使用股票代码和公司简称：

```text
company_id = <股票代码>-<公司简称>
company_path = companies/<company_id>/
```

禁止把市场、报告截止日、报告类型、公告日期、来源或 hash 写入 `company_id`、`company_short_name` 或公司目录名。

正确示例：

```text
companies/600104-上汽集团/
```

错误示例：

```text
companies/600104-上汽集团_CN_600104_2025-12-31_年报_2026-04-01_manual_180a0748/
```

## 报告实例

报告实例存入公司目录下：

```text
companies/<company_id>/reports/<报告年度>-<报告类型slug>/
```

年报示例：

```text
companies/600104-上汽集团/reports/2025-annual/
```

报告目录标准文件：

- `report.md`
- `report.json`
- `document_full.json`
- `images/`
- `artifact_manifest.json`，若上游提供

`source_filename` 和从 PDF 文件名解析出的 `source_filename_metadata` 必须保存在 `company.json.reports[]`、`reports/<report_id>/report.json` 和 `_meta/report_catalog.json` 中。

## 证据链

任何指标、事实、claim、关系、注释映射或 PostgreSQL 行，至少应能回溯到：

- `stock_code`
- `company_id`
- `report_id`
- `task_id`
- `source_filename`
- `source_filename_metadata`
- `pdf_page_number`
- `table_index` 或 `md_line`
- `evidence_id`，若该层生成了 evidence 对象

PDF 原页和解析结果由 `/home/maoyd/pdf2md_web` 提供，wiki 只复制报告正文、结构化结果、被引用或高价值图片，不复制全量 `pdf_pages/`。

## 派生层

`semantic/`、`graph/`、`obsidian/`、`tracking/` 和 PostgreSQL 不得重新发明公司路径。它们必须继承：

```text
company_id = <股票代码>-<公司简称>
report_id = <报告年度>-<报告类型slug>
```

语义层、Obsidian 节点和 PostgreSQL 表可以拥有自己的对象 ID，但必须保留 `stock_code`、`company_id`、`report_id` 和证据定位字段。

## PostgreSQL

PostgreSQL 建议字段约束：

- 公司表主键优先使用 `stock_code`，同时保存 `company_id`、`company_short_name`、`company_full_name`、`company_path`。
- 报告表唯一键使用 `(stock_code, report_id)`，保存 `source_filename`、`source_filename_metadata`、`task_id`。
- 指标、事实、claim、关系表必须保存 `stock_code`、`company_id`、`report_id`、`task_id` 和证据定位字段。
- 不得从 `company_id` 反解析业务身份；业务锚点永远是 `stock_code`，`company_id` 是 wiki 路径技术 ID。

## 校验

命名契约校验：

```bash
python3 /home/maoyd/wiki/wikiset/validate_wiki_naming.py --wiki-root /home/maoyd/wiki
```

现有 wiki 修复：

```bash
python3 /home/maoyd/wiki/wikiset/repair_wiki_naming.py --wiki-root /home/maoyd/wiki
```
