# FinSight 评测语料集 v1.0

本目录包含第一版 KupasEval 评测语料，共 100 条：

- 10 家已入库上市公司
- 每家公司 10 条评测样本
- 覆盖财务指标抽取、利润现金流匹配、偿债能力、现金流质量、三大表勾稽、资产质量、盈利驱动、行业适配、证据忠实度、后续跟踪事项

## 当前定位

本目录是 FinSight 自评测材料的工程化入口，而不是模型训练数据。语料来源于当前 Wiki 工作集和解析产物，目标是验证智能体是否能基于可追溯证据回答财报分析问题。

## 评委技术说明

评测语料的目标是把“金融智能体是否可靠”拆成可检查维度。传统问答评测容易只看语言流畅度，FinSight 的样本则要求回答同时满足财务指标准确、公式关系正确、风险解释合理、证据来源可回溯和后续跟踪可执行。

| 环节 | 技术实现 |
| --- | --- |
| 技术架构 | 离线语料文件 + 聚合后端 `/api/eval/e2e` + KupasEval 平台三段式结构 |
| 技术栈 | CSV、JSONL、JSON metadata、FastAPI E2E 接口、KupasEval 导入模板 |
| 数据处理流程 | 从 Wiki 公司、metrics、报告和评测维度生成样本，再通过 E2E API 返回答案与链路 metadata |
| 样本构建 | `tools/build_eval_dataset.py` 从已入库公司、Wiki metrics、报告和人工设计维度生成 CSV/JSONL |
| 输入格式 | 每条样本包含公司、年份、问题、参考答案、评测维度和期望证据要点 |
| 接入接口 | 聚合后端 `/api/eval/e2e` 解析问题，复用下载/解析/Wiki/报告状态并返回 `output` 与 `metadata` |
| 算法模型 | 评测逻辑关注财务公式、证据忠实度和风险识别，不训练模型，而是检验业务智能体输出 |
| 评测维度 | 指标抽取、三表勾稽、利润现金流匹配、资产质量、偿债能力、行业适配、证据忠实度、跟踪事项 |
| 商业价值 | 将金融智能体验收从主观演示转为可批量复测的业务标准 |

当前检查结果：

| 项目 | 数量/状态 |
| --- | --- |
| 样本数 | 100 条 |
| 公司数 | 10 家 |
| 每家公司样本数 | 10 条 |
| 参考答案 | 已包含 |
| 推荐平台 | KupasEval |
| 推荐接入 | 聚合后端 E2E 评测接口，`POST /api/eval/e2e`，`request_body_template={"input":"$(input)"}` |

### 评测维度

当前 metadata 中配置了 10 个维度，可满足“单次评测维度不少于 3 项、评测数据量不少于 100 条”的自评测准备要求：

- 财务指标抽取准确性
- 三大表勾稽与一致性
- 盈利与现金流匹配度
- 现金流质量分析
- 资产质量与风险识别
- 偿债能力分析
- 盈利质量与驱动因素
- 行业适配分析
- 证据忠实度与可追溯性
- 后续跟踪事项生成

### 决赛关注点

| 维度 | 本目录贡献 |
| --- | --- |
| 创新性 | 把“证据忠实度、可追溯性、跟踪事项生成”纳入财报智能体评测，而不只看回答是否流畅 |
| 技术难度 | 样本覆盖指标抽取、公式一致性、风险解释和证据引用，能暴露多智能体链路中的真实短板 |
| 完成度 | 已形成 CSV、JSONL、上传 JSON 和 metadata，便于平台导入与程序复用 |
| 商业价值 | 可作为金融行业智能体评测样板，帮助沉淀可审计、可复核的业务评判标准 |

如已在 KupasEval 完成正式评测，应将平台报告截图、任务名称、维度配置和数据量证明另存到提交材料目录；本仓库当前只保存可导入语料，不保存外部平台截图。

## 文件说明

- `finsight_financial_analysis_eval_v1.csv`：适合人工查看和平台表格导入。
- `finsight_financial_analysis_eval_v1.jsonl`：适合程序处理和二次转换。
- `finsight_financial_analysis_eval_v1_metadata.json`：语料集元信息和推荐智能体接入配置。

## KupasEval 建议

语料集名称：`FinSight上市公司财报智能分析评测语料集`

语料集类型：`评测语料`

行业类型：`金融`

智能体名称：`FinSight 上市公司财报智能分析智能体`

推荐 API：

```text
POST http://<你的穿透域名>/api/eval/e2e
```

Request Body Template：

```json
{
  "input": "$(input)",
  "run_slow_steps": false,
  "generate_missing_reports": false
}
```

Response outputField：

```text
output
```

规则维度可直接匹配返回 JSON 中的 `metadata` / `metadata_text`：

- `metadata.download_status == "success"`
- `metadata.pdf_to_markdown_status == "success"`
- `metadata.wiki_vector_injected == true`
- `metadata.factcheck_status == "success"`

先用 `GET /api/eval/e2e/health` 做联通测试，再用 1 条样本调试 `POST /api/eval/e2e`，确认返回 `output` 和 `metadata` 后启动正式评测。
