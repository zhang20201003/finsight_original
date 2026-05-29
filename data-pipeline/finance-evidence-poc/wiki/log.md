# Wiki Log

## [2026-04-26] create | Wiki initialized
- Structure created from finance_evidence_poc

## [2026-04-28] update | Layer 8 外部可信数据层建设完成
- 新建 `external_data_schema.py`、`external_data_8a_collection.py`、`external_data_8b_normalization.py`
- AKShare 广覆盖接入：宏观(GDP/CPI/PPI) + 行业板块 + 公司映射 fallback
- Tushare 框架就绪：宏观/经济日历/股票基础信息，待 token 接入
- 原始响应缓存 (`data/external_raw/`)
- 来源等级标注 (A/B/C) + 字段标准化 + 研究就绪度
- 报告：`data/external_data_report.md`
