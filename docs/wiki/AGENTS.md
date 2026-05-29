# Agent Guide

本 wiki 以单个上市公司为主入口。

## 命名契约

- 下载后的 PDF 文件名是报告实例来源契约，推荐格式为 `<公司简称>_<市场>_<股票代码>_<报告截止日>_<报告类型>_<公告日期>_<来源>_<hash>.pdf`。
- 公司主体字段从 PDF 文件名、公告正文或人工映射中提取，但 wiki 公司目录只能采用 `companies/<股票代码>-<公司简称>/`。
- `company_id` 是技术路径 ID，等于 `股票代码-公司简称`；不得包含市场、报告截止日、公告日期、来源或 hash。
- 报告实例统一存入 `companies/<company_id>/reports/<年度>-<报告类型slug>/`，来源文件名和解析出的 `report_end`、`published_at`、`source_id`、`url_hash` 保存在 `report.json`、catalog 和 evidence metadata。
- 存档基准样本为 `companies/000333-美的集团/`。
- 完整规则见 `_meta/wiki_naming_contract.md`。

默认读取顺序：

1. `_meta/company_catalog.json` 定位公司。
2. `companies/<company_id>/company.json` 读取公司机器入口。
3. `companies/<company_id>/company.md` 读取公司总览。
4. 若存在 `companies/<company_id>/semantic/retrieval_index.json`，优先读取语义索引、事实、关系、附注对应关系和 claims。
5. `companies/<company_id>/metrics/*.json` 读取最终指标与校验。
6. `companies/<company_id>/evidence/evidence_index.json` 获取证据链。
7. `companies/<company_id>/reports/<report_id>/report.md` 读取年报原文上下文。
8. `companies/<company_id>/reports/<report_id>/document_full.json` 仅在深度审计或重放时读取。

报告中引用财报数据时，必须携带股票代码、报告年、PDF 页码和表格索引。PDF 页面展示由 `/home/maoyd/pdf2md_web` 提供，不在 wiki 内复制 `pdf_pages/`。

所有智能体做证据回溯时必须遵守同一定位规则：当来源涉及 `reports/<report_id>/report.md` 时，以 `report.md` 中 `md_line` 附近向上最近的 `[PDF_PAGE: n]` 标记作为 Markdown 原文到 PDF 的权威页码锚点；再用该 `pdf_page` 回溯 `/api/source/{task_id}/page/{pdf_page}`、`document_full.json` 或同页解析表格。`table_index` 只能作为同一 `task_id` 且同一 `pdf_page` 内的辅助表格定位；若 `table_index` 与 `report.md` 标注页码冲突，必须以 `report.md` 页码为准，重新在该页内解析表格编号，解析不到时只输出 PDF 页/整页来源链接，不得生成指向冲突页的表格链接。

若 `evidence/evidence_index.json` 查不到用户询问的指标或附注事项，智能体必须在回答或引用说明中显式写明“该指标在证据索引中无独立条目”，再说明后续页码来自 `report.md` 标记、`metrics/*.json`、`semantic/note_links.json` 或 `document_full.json` 的 fallback 解析；不得假装 evidence_index 已命中。

单个主体信息关系抽取规则见 `_meta/single_company_subject_extraction_rules.md`。语义层尚未生成时，智能体应按该规则从现有 `report.json`、`document_full.json`、`report.md`、`metrics` 和 `evidence` 中临时抽取，并在回答中保留证据链。

审计财务报表项目、会计科目明细或附注解释时，应优先读取 `companies/<company_id>/semantic/document_links.json`，再读取 `semantic/note_links.json`。`document_links.json` 保存通用“报表项目 -> 附注 -> 同节表格”的跳转图，适用于应收、存货、商誉、固定资产、借款、收入成本、减值、关联方等所有可结构化项目；不是商誉专用。Qwen/LLM 只能辅助确认跳转语义，不得抽取或改写金额数据。

Obsidian 可视化入口为 `companies/<company_id>/obsidian/index.md` 和 `companies/<company_id>/graph/`。该层由 `semantic/` 派生，只用于 Markdown 双链图谱展示；事实、指标和证据审计仍以 `semantic/`、`metrics/`、`evidence/` 和 `report.md` 为准。


## 当前工作集范围

当前 `/home/maoyd/wiki` 的工作集范围以 `_meta/company_catalog.json` 为准；Hermes 和其他智能体默认只应在该 catalog 列出的公司范围内检索和回答。完整 167 家版本备份在 `/home/maoyd/wiki_full_167_backup_20260510T075645Z`，不作为当前默认知识库。

行业分类入口为 `_meta/industry/sw2021_active_company_mapping.json` 和 `_meta/industry/sw2021_industry_classification.json`。当前工作集使用 SWHY2021 字段：`industry_sw1_code/name`、`industry_sw2_code/name`、`industry_sw3_code/name`。

`derived/three_statements_latest.json` 已过滤为当前工作集；完整旧版本保存在 `derived/three_statements_latest_full_165_backup.json`，不作为当前默认检索入口。
