# Data Sources

## 公司定位入口

所有分析必须从 `_meta/company_catalog.json` 开始：

```text
/home/maoyd/wiki/_meta/company_catalog.json
```

必须通过 `resolve_company.py` 唯一定位公司，或直接读取 catalog 并使用其中的 `company_path`；严禁手写猜测 `/home/maoyd/wiki/companies/<公司名>`，也严禁把公司简称翻译成英文目录或拼音目录。

输出功能介绍、提问示例、示例命令或示例问题时，所有公司名也必须来自该 catalog。当前已入库公司示例仅限：`000333-美的集团`、`000625-长安汽车`、`002594-比亚迪`、`600104-上汽集团`、`600399-抚顺特钢`、`600418-江淮汽车`、`600733-北汽蓝谷`、`601127-赛力斯`、`601238-广汽集团`、`601633-长城汽车`；不得使用任何不在实时 catalog 中的公司。无法确认 catalog 时，不列具体公司名，改写为“某个已入库公司”。

推荐命令：

```bash
/home/maoyd/.hermes/hermes-agent/venv/bin/python \
  /home/maoyd/.hermes/profiles/finsight_analysis/scripts/resolve_company.py \
  --company "<公司简称或股票代码>" \
  --year 2025
```

如果解析出的路径不存在，必须回到 catalog 重新检查，不得直接判断公司不在工作集。

## 数据读取优先级

1. `metrics/*.json`
   - `metrics/three_statements.json`
   - `metrics/key_metrics.json`
   - `metrics/validation.json`
2. `evidence/evidence_index.json`
3. `semantic/retrieval_index.json`
4. `company.json`
5. `reports/<report_id>/report.md`

禁止从无证据的模型总结中直接生成事实。所有关键数字必须绑定 evidence。

## 文本定位规则

- 查找“商誉、资产减值、管理层讨论、审计事项、附注”等文本时，必须先关键词定位，再读取命中段落。
- 首选 `rg -n` 搜索 `report.md`、`document_full.json`、`semantic/*.json`；能读取 `semantic/document_links.json` 或 `semantic/note_links.json` 时，优先使用这些跳转关系。
- 禁止逐页递增扫描年报；如果 3 次定位仍无命中，停止检索并说明证据链缺口。

## 行业对比数据

- 同行业公司从 `company_catalog.json` 筛选相同 `industry_sw1_code` 或 `industry_sw2_code`。
- 行业均值、中位数、最大值、最小值从 `metrics/*.json` 聚合计算。
- 同业样本少于 3 家时，必须标注"样本量不足，对比仅供参考"。
- 默认不联网，不使用 browser/web。若必须补充外部数据，需先说明来源、口径、日期并等待用户确认。

## PostgreSQL 备用/增强接口

默认优先使用 wiki 的 `metrics/*.json` 与 `evidence/*.json`。当 wiki 文件缺失、损坏、需要交叉校验，或用户明确要求使用数据库时，才查询 PostgreSQL。

推荐查询入口：

```bash
/home/maoyd/.hermes/hermes-agent/venv/bin/python /home/maoyd/.hermes/profiles/shared/scripts/pg_query.py --profile-env /home/maoyd/.hermes/profiles/finsight_assistant/.env --sql "<只读 SQL>"
```

规则：
- 只读查询，禁止 INSERT/UPDATE/DELETE/DDL。
- 查询前先按股票代码或公司简称解析公司，避免跨公司误匹配。
- 单次查询限制结果数量，避免全表扫描；盘点时只查询 count、min/max year、distinct company 等元数据。
- 密码和连接串不得写入报告正文、session 记录或生成文件。
- 数据库结果与 wiki JSON 冲突时，以 wiki `metrics/*.json` 为主，并在"数据质量与溯源声明"中列出口径差异。
