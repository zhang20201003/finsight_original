# Layer 8 — 外部可信数据层

## 职责

第 8 层负责从外部数据源采集、缓存、标准化，为第 9 层研究/报告层提供可信赖的外部数据输入。

内部拆分为 **8A 采集层** 和 **8B 整理层**：

- **8A** 负责对接原始外部接口，保留原始响应缓存
- **8B** 负责字段标准化、来源等级标注、时间戳管理、研究就绪度判定

第 9 层编排不直接碰外部接口，只读整理好的外部数据。

## 来源分工

| 来源 | 优先级 | 适合场景 | 来源等级 |
|---|---|---|---|
| AKShare | P1 | 广覆盖、快接入、公开财经抓取适配（行情、宏观、行业） | C |
| Tushare | P2 | 结构化研究数据、宏观/经济日程、稳定 schema | B |
| 官方监管/协会 | P3 | 权威直接源（交易所、CSRC、行业协会） | A |

来源等级说明：
- **A** — 官方监管/交易所/协会直接源
- **B** — 结构化商业 API（Tushare 等），schema 稳定，适合研究层
- **C** — 公开爬取数据（AKShare 等），覆盖面广，schema 可能变动

## 模块结构

```
src/finance_evidence_poc/
├── external_data_schema.py       # 数据模型与配置
├── external_data_8a_collection.py # 8A 采集：AKShareCollector, TushareCollector, RawCacheManager
├── external_data_8b_normalization.py # 8B 整理：ExternalDataNormalizer
├── external_data.py              # 8 层主编排器
└── external_reporting.py         # 8 层报告生成
```

## 输出数据

| 文件/表 | 说明 |
|---|---|
| `data/external.duckdb` | 主数据库，含原始缓存注册表 + 标准化表 |
| `data/external_raw/*.parquet` | 原始接口响应缓存（按来源+API+时间戳命名） |
| `data/external_macro_data.parquet` | 宏观经济指标（GDP/CPI/PPI 等） |
| `data/external_market_quotes.parquet` | 市场行情数据 |
| `data/external_economic_calendar.parquet` | 经济日历/交易日历 |
| `data/external_company_mapping.parquet` | 公司名 ↔ 股票代码映射 |
| `data/external_company_status.parquet` | 兼容旧版的公司状态表 |
| `data/external_data_report.md` | 人可读的第 8 层报告 |

## 运行方式

```bash
cd /home/maoyd/finance_evidence_poc
. .venv/bin/activate
PYTHONPATH=src python scripts/build_external_probe.py
```

可选环境变量：
- `TUSHARE_TOKEN` — 启用 Tushare 采集（需要有效 token 和积分）

## 当前状态（POC）

- AKShare 宏观数据（GDP/CPI/PPI）已接入，约 500+ 条记录
- AKShare 行业板块数据已接入
- 公司映射通过 `stock_info_a_code_name` 做 fallback 匹配
- Tushare 框架已就绪，待接入 token 后可自动启用
