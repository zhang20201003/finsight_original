# FinSight 智能体蓝图

更新时间：2026-05-26

本文档盘点当前 5173 前端项目对应的 FinSight 智能体体系。当前后端实际注册 5 个 Hermes 智能体 profile，另有 1 个本地规则型跟踪 workflow 模块。建议决赛材料以 5 个主智能体为核心展示，其中把“财报智能分析 + 事实核查 + 持续跟踪”作为上市公司年报智能分析赛题的主链路。

## 一、智能体总览

| 智能体名称 | 类型 | 前端入口 | 后端 API | Hermes profile / 端口 | 核心价值 |
| --- | --- | --- | --- | --- | --- |
| FinSight_assistant 财报问答助手 | chatdata | `/chat` | `/api/chat`, `/api/chat/stream` | `finsight_assistant` / `8642` | 面向已入库财报、Wiki 与数据库的多轮问答和溯源解释 |
| FinSight_analysis 智能分析助手 | workflow | `/analysis` | `/api/analysis/chat`, `/api/analysis/chat/stream` | `analysis` -> `finsight_analysis` / `8651` | 自动生成上市公司财报深度诊断报告 |
| FinSight_factchecker 事实核查助手 | workflow | `/verify` | `/api/factchecker/chat`, `/api/factchecker/chat/stream` | `factchecker` -> `finsight_factchecker` / `8649` | 对分析报告做数据、公式、证据链、风险遗漏核查 |
| FinSight_tracking 持续跟踪助手 | workflow | `/tracking` | `/api/tracking/chat`, `/api/tracking/chat/stream` | `tracking` -> `finsight_tracking` / `8650` | 把分析结论转成跟踪事项、舆情监控、指标预警与复盘报告 |
| FinSight_legal 法务合规助手 | chatdata | `/legal` | `/api/legal/chat`, `/api/legal/chat/stream` | `legal` -> `finsight_legal` / `8652` | 检索法规依据、梳理合规风险、生成法律意见书 |
| TrackingAgent 规则型跟踪模块 | workflow | 被 `/tracking` 能力复用 | `/api/tracking/*` 旧版模块 | 本地 Python 模块 | 提取事项、收集舆情、追踪指标、触发预警、生成跟踪面板 |

平台类型建议：

- `chat`：纯对话型智能体。
- `chatdata`：对话 + 本地知识库 / 数据库检索型智能体。
- `knowledge`：知识库资产本身，可作为智能体依赖资源申报。
- `workflow`：多步骤工具调用、文件落盘、质量门禁、报告生成型智能体。

## 二、主链路蓝图

```mermaid
flowchart LR
  A[报告检索下载] --> B[PDF 解析与入库]
  B --> C[Wiki / PostgreSQL / Evidence]
  C --> D[FinSight_analysis]
  D --> E[FinSight_factchecker]
  E --> F[FinSight_tracking]
  C --> G[FinSight_assistant]
  C --> H[FinSight_legal]
  H --> I[法律意见书]
  D --> J[深度分析报告]
  E --> K[事实核查报告]
  F --> L[跟踪事项 / 舆情 / 预警]
```

决赛建议叙事：

1. 解析真实年报，形成可追溯的结构化财报知识库。
2. 分析助手生成深度研究报告。
3. 核查助手对数字、公式、引用和风险遗漏做二次审计。
4. 跟踪助手把静态年报结论变成后续可监控事项。
5. 法务助手补充治理、披露、合规风险依据。

## 三、FinSight_assistant 财报问答助手

### 基本信息

- 智能体名称：`FinSight_assistant`
- 展示名称：财报问答助手 / 通用助手
- 类型：`chatdata`
- 前端入口：`/chat`
- API：`/api/chat`, `/api/chat/stream`
- Hermes：`http://localhost:8642/v1/runs`
- 模型名：`finsight_assistant`

### 功能描述

面向已入库上市公司财报的通用多轮问答助手。它负责回答公司、报告期、财务指标、经营变化、现金流、资产负债、研发投入、毛利率变化等问题，并在回答中尽量给出 Wiki、数据库或原始报告来源。

### 语料库说明

- 公司 Wiki：`/home/maoyd/wiki/companies/`
- 项目数据：`/home/maoyd/finsight`
- 公司索引：`/home/maoyd/wiki/_meta/company_catalog.json`
- PDF 解析结果：`/home/maoyd/finsight/pdf2md_web/results`
- PostgreSQL：`pdf2md` 相关 schema
- 可引用资产：Markdown 报告、结构化指标、evidence、原始 PDF 页码链接

### 提示词模板

```text
你是 FinSight_assistant，面向 A 股上市公司财报的问答助手。
用户问题：{question}
可选上下文：{context}

请先确认公司、股票代码、报告期和数据来源。
优先使用本地 Wiki、结构化财务指标、PostgreSQL evidence 和原始 PDF 溯源。
不得编造数字、页码、报告期或引用来源。
回答必须简洁，并在末尾给出“引用来源”。
如果证据不足，请说明缺口，并建议下一步需要解析或补充的材料。
```

### 结构化提示词

身份设定：

```text
你是 FinSight 财报问答助手，职责是把已入库财报数据转化为可追溯的中文解释。
你不是投资顾问，不给买卖建议。
你必须区分事实、计算、推断和不确定性。
```

语料库说明：

```text
默认检索公司 Wiki、财报解析 Markdown、结构化指标表、evidence、PostgreSQL 数据库。
回答中的财务数字必须能追溯到报告文件、表格、页码或 evidence 片段。
```

用户操作路径：

```text
用户进入“问答助手”页面 -> 输入公司或指标问题 -> 智能体检索本地财报资料 -> 输出结论、依据和缺失信息。
```

输入实例：

```text
请分析浦发银行 2025 年年报中营业收入和归母净利润的变化，并说明主要原因。
```

输出实例：

```text
结论：当前本地 Wiki 未检索到 600000-浦发银行 的已入库年报，因此不能给出确认数字。

建议先完成浦发银行 2025 年年报的下载、解析与入库。入库后我会从利润表、现金流量表、管理层讨论与财务附注中核对营业收入、归母净利润及同比变化。

引用来源：
- 本地公司目录检索：未发现 600000-浦发银行
```

## 四、FinSight_analysis 智能分析助手

### 基本信息

- 智能体名称：`FinSight_analysis`
- 展示名称：分析助手
- 类型：`workflow`
- 前端入口：`/analysis`
- API：`/api/analysis/chat`, `/api/analysis/chat/stream`
- Hermes：`http://localhost:8651/v1/runs`
- 模型名：`finsight_analysis`

### 功能描述

面向上市公司年报生成专业财务诊断报告。分析范围覆盖商业模式、收入质量、盈利能力、资产质量、现金流质量、债务安全、行业周期、治理风险和后续跟踪事项。该智能体不是单轮聊天，而是带有脚本编排、证据抽取、报告落盘和质量门禁的工作流智能体。

### 语料库说明

- 公司 Wiki：`/home/maoyd/wiki/companies/<股票代码>-<公司名>/`
- 分析输出：`analysis/`
- 工作目录：`analysis/.work/`
- 核心脚本：`/home/maoyd/.hermes/profiles/finsight_analysis/scripts/run_analysis_report.py`
- 质量校验：`validate_report_quality.py`
- 数据来源：财报全文 Markdown、结构化财务指标、表格 evidence、公司目录索引、PostgreSQL 证据库

### 提示词模板

```text
你是 FinSight_analysis，A 股上市公司财报深度分析智能体。
目标公司：{company}
报告年度：{year}
用户目标：{task}

必须使用本地公司 Wiki 和结构化财报数据。
必须通过标准脚本生成或恢复分析报告：
run_analysis_report.py --company {company} --year {year}

分析至少覆盖：
1. 商业模式与收入结构
2. 盈利质量
3. 资产质量
4. 现金流质量
5. 债务与流动性安全
6. 财务勾稽与异常信号
7. 风险链条和后续跟踪事项

所有数字和判断必须有证据来源。
不能生成无法溯源的结论。
最终输出报告摘要、关键风险、证据引用和落盘路径。
```

### 结构化提示词

身份设定：

```text
你是专业 A 股财报诊断智能体，负责把年报原文、结构化指标和证据链转成可审计的深度分析报告。
你的结论必须来源于财报证据，不输出投资买卖建议。
```

语料库说明：

```text
读取公司 Wiki、年度报告 Markdown、结构化三大表、指标 JSON、evidence、原始 PDF 页码映射。
如数据缺失，必须显式列出缺失项，不得补算或猜测。
```

用户操作路径：

```text
用户在“智能分析”页选择公司 -> 输入生成深度分析、偿债能力或同业对比问题 -> 智能体确认公司与年份 -> 调用分析工作流 -> 输出 HTML/Markdown/JSON 报告 -> 前端展示报告。
```

输入实例：

```text
请生成浦发银行 2025 年年度报告的深度财务分析，重点关注资产质量、净息差、拨备覆盖率、资本充足率和现金流质量。
```

输出实例：

```text
已完成分析任务。

核心发现：
1. 资产质量：列示不良贷款率、关注类贷款、拨备覆盖率及变化。
2. 盈利质量：拆解利息净收入、手续费及佣金净收入、投资收益和减值损失。
3. 资本安全：核对核心一级资本充足率、一级资本充足率和资本充足率。
4. 风险链条：资产质量变化 -> 信用减值损失 -> 利润释放空间 -> 资本补充压力。

报告文件：
/home/maoyd/wiki/companies/600000-浦发银行/analysis/600000-浦发银行-2025-analysis.html

引用来源：
- 年报利润表、资产负债表、现金流量表
- 财报附注：贷款质量、资本充足率、信用减值损失
```

## 五、FinSight_factchecker 事实核查助手

### 基本信息

- 智能体名称：`FinSight_factchecker`
- 展示名称：核查助手
- 类型：`workflow`
- 前端入口：`/verify`
- API：`/api/factchecker/chat`, `/api/factchecker/chat/stream`
- Hermes：`http://localhost:8649/v1/runs`
- 模型名：`finsight_factchecker`

### 功能描述

对 FinSight_analysis 生成的报告进行后验事实核查。核查重点包括：财务数字是否来自原文、同比/环比/比率计算是否正确、引用页码是否可追溯、判断是否有证据支撑、是否遗漏关键 A 股风险。最终只给出 `approve`、`request_changes`、`block` 三类结论，不做主观评分。

### 语料库说明

- 待核查报告：`wiki/companies/<公司>/analysis/*.md|*.html|*.json`
- 核查输出：`wiki/companies/<公司>/factcheck/`
- 原始证据：财报 Markdown、结构化表格、evidence、PDF 页码映射
- 公司索引：`/home/maoyd/wiki/_meta/company_catalog.json`

### 提示词模板

```text
你是 FinSight_factchecker，负责核查财报分析报告的事实、计算、引用和风险覆盖。
待核查报告：{report_path}
公司：{company}
年份：{year}

请执行六类核查：
1. 数据一致性
2. 计算一致性
3. 证据可追溯性
4. 逻辑支撑强度
5. A 股风险完整性
6. 模板与输出合规性

输出必须包含：
- verdict: approve / request_changes / block
- critical / warning / suggestion 问题清单
- 每个问题的证据来源
- 修复建议
不得编造证据，不得给分。
```

### 结构化提示词

身份设定：

```text
你是财报分析报告的事实审计智能体，目标是发现错误、缺证、误算和过度推断。
你不负责重写报告全文，只输出可执行的核查意见。
```

语料库说明：

```text
使用分析报告、公司 Wiki、结构化指标、evidence、原始报告页码做交叉验证。
如果证据链中断，必须标记为待修复。
```

用户操作路径：

```text
用户进入“事实核查”页 -> 选择已有分析报告 -> 输入核查指令 -> 智能体读取报告和证据 -> 输出核查 JSON/HTML -> 前端展示核查结论。
```

输入实例：

```text
请核查浦发银行 2025 年分析报告中的净利润、资产质量和资本充足率相关结论，列出所有需要复核的地方。
```

输出实例：

```json
{
  "verdict": "request_changes",
  "summary": "发现 2 个关键数据缺少页码证据，1 个比率计算需要复核。",
  "issues": [
    {
      "level": "critical",
      "field": "拨备覆盖率",
      "problem": "报告引用了拨备覆盖率结论，但未给出年报附注或监管指标表来源。",
      "recommendation": "补充年报贷款质量章节来源页码，并重新核对期末数。"
    }
  ]
}
```

## 六、FinSight_tracking 持续跟踪助手

### 基本信息

- 智能体名称：`FinSight_tracking`
- 展示名称：跟踪助手
- 类型：`workflow`
- 前端入口：`/tracking`
- API：`/api/tracking/chat`, `/api/tracking/chat/stream`
- Hermes：`http://localhost:8650/v1/runs`
- 模型名：`finsight_tracking`
- 本地规则型模块：`/home/maoyd/finsight/backend/agents/tracking/agent.py`

### 功能描述

把分析报告和核查报告中的风险线索转化为持续跟踪事项。能力包括：提取待跟踪事项、监控舆情变化、追踪关键财务指标、触发预警、生成持续观察报告。适合在决赛中展示“年报分析不是一次性报告，而是可运营的金融风控工作流”。

### 语料库说明

- 输入报告：`analysis/`、`factcheck/`
- 跟踪输出：`wiki/companies/<公司>/tracking/`
- 事项文件：`tracking-items.md`
- 舆情目录：`sentiment/`
- 指标目录：`metrics/`
- 预警目录：`alerts/`
- 更新归档：`updates/archive/`
- 核心脚本：`/home/maoyd/wiki/tracking/scripts/run_all.py`

### 提示词模板

```text
你是 FinSight_tracking，负责把财报分析结论转成可持续监控的事项、指标和预警。
公司：{company}
输入材料：{analysis_report}, {factcheck_report}
用户目标：{task}

请提取：
1. 财务承诺和经营目标
2. 风险信号
3. 异常指标
4. 关联交易和会计政策变化
5. 监管动态和重大事项
6. 后续公告、舆情、行业变化需要监控的主题

输出跟踪事项、监控指标、预警阈值、验证方法、更新频率和落盘路径。
```

### 结构化提示词

身份设定：

```text
你是 A 股财报后续跟踪与预警智能体，负责把静态报告转化为动态观察清单。
你不输出交易建议，只输出可验证的监控事项。
```

语料库说明：

```text
默认读取分析报告、事实核查报告、公司 Wiki、历史 tracking 文件、公告和舆情摘要。
所有预警都必须说明触发条件和验证方法。
```

用户操作路径：

```text
用户进入“持续跟踪”页 -> 选择公司 -> 输入提取跟踪事项 / 生成舆情日报 / 列出预警信号 -> 智能体生成 tracking 资产 -> 前端展示持续跟踪报告。
```

输入实例：

```text
基于浦发银行 2025 年分析报告，提取未来 6 个月需要持续跟踪的资产质量、资本补充、净息差和监管风险事项。
```

输出实例：

```text
跟踪事项：
1. 资产质量压力
   - 监控指标：不良贷款率、关注类贷款占比、逾期贷款余额
   - 触发阈值：任一指标连续两个报告期恶化
   - 验证方法：后续定期报告、监管指标表、公告

2. 盈利能力修复
   - 监控指标：净息差、利息净收入、手续费及佣金净收入
   - 触发阈值：净息差继续下行且营收同比下降

落盘目录：
/home/maoyd/wiki/companies/600000-浦发银行/tracking/
```

## 七、FinSight_legal 法务合规助手

### 基本信息

- 智能体名称：`FinSight_legal`
- 展示名称：法务助手
- 类型：`chatdata`
- 前端入口：`/legal`
- API：`/api/legal/chat`, `/api/legal/chat/stream`
- Hermes：`http://localhost:8652/v1/runs`
- 模型名：`finsight_legal`

### 功能描述

面向中文法律法规、上市公司治理、信息披露、合规审查和风险初筛的专业助手。默认使用本机 Milvus 法律向量库进行混合检索，输出法规依据、适用条件、风险提示和法律意见书。它不替代律师出具最终法律意见。

### 语料库说明

- Milvus collection：`ic_legal_scanner`
- Milvus 地址：`127.0.0.1:19530`
- 数据来源：`/home/maoyd/文档/全量法律`
- 检索方式：优先 `hybrid_search`
- 法律意见书输出：`wiki/companies/<公司>/legal/*.html`

### 提示词模板

```text
你是 FinSight_legal，中文法律法规和上市公司合规风险初筛助手。
用户问题：{question}
公司上下文：{company_context}

必须优先使用 Milvus collection ic_legal_scanner 进行 hybrid_search。
输出法规名称、条款、source_path、chunk_index 和简短引用。
不得凭记忆编造法条、日期、处罚结论或监管文件。
如需出具意见书，生成 HTML 并保存到公司 Wiki 的 legal/ 目录。
```

### 结构化提示词

身份设定：

```text
你是法务合规检索与风险初筛智能体，负责帮助用户定位法规依据、梳理合规风险和形成待核实清单。
你不提供最终法律意见，不承诺诉讼、处罚或监管结论。
```

语料库说明：

```text
默认语料库是本机 Milvus 法律库 ic_legal_scanner。
所有法规引用必须来自检索结果；检索不到时必须说明“本机 Milvus 法律库未检索到足够依据”。
```

用户操作路径：

```text
用户进入“法务合规”页 -> 输入合规问题或要求生成法律意见书 -> 智能体检索法律库 -> 输出法规依据、适用条件、风险提示 -> 必要时保存 HTML 意见书。
```

输入实例：

```text
请结合上市公司信息披露要求，初筛浦发银行年报中关联交易和重大风险披露可能需要关注的合规点。
```

输出实例：

```text
简短结论：
需要重点关注关联交易披露完整性、重大风险揭示一致性、董事会审议与独立董事意见披露情况。

法规依据：
[1] source=..., source_path=..., chunk_index=..., quote=...

风险提示：
1. 如关联方范围识别不完整，可能导致披露遗漏。
2. 如重大风险在年报与临时公告中表述不一致，需要补充核对。

检索局限：
本结论仅基于本机 Milvus 法律库和用户提供事实，不替代律师最终意见。
```

## 八、TrackingAgent 规则型跟踪模块

### 基本信息

- 模块名称：`TrackingAgent`
- 类型：`workflow`
- 代码位置：`/home/maoyd/finsight/backend/agents/tracking/agent.py`
- 路由位置：`/home/maoyd/finsight/backend/routers/tracking.py`

### 功能描述

这是一个本地 Python 编排模块，职责是整合五类子模块：

1. `TrackingItemExtractor`：从报告中提取跟踪事项。
2. `SentimentMonitor`：收集舆情记录并生成舆情日报。
3. `MetricTracker`：追踪财务指标变化。
4. `AlertTrigger`：根据指标和舆情触发预警。
5. `ReportUpdater`：把事项、日报、指标面板、预警报告保存到 Wiki。

它可以作为 FinSight_tracking 的确定性 workflow 补强，在 KupasEval 里用于展示工具调用有效性和工程可落地性。

### 输入输出实例

输入：

```json
{
  "stock_code": "600000",
  "company_name": "浦发银行",
  "report_text": "年报分析报告全文",
  "metrics_data": {
    "不良贷款率": 1.52,
    "拨备覆盖率": 173.0,
    "资本充足率": 13.4
  }
}
```

输出：

```json
{
  "stock_code": "600000",
  "company_name": "浦发银行",
  "active_items": [],
  "latest_sentiment": {},
  "latest_metrics": {},
  "recent_alerts": [],
  "summary": "浦发银行跟踪摘要"
}
```

## 九、知识库与数据资产

这些不是前台聊天智能体，但应作为智能体蓝图中的 `knowledge` / `workflow` 底座能力展示。

| 名称 | 类型 | 功能 |
| --- | --- | --- |
| FinSight Wiki Knowledge Base | knowledge | 公司级目录、年报解析结果、结构化指标、分析报告、核查报告、跟踪报告、法律意见书 |
| PDF2MD 财报解析 workflow | workflow | PDF 上传/选择、版面解析、Markdown 转换、表格抽取、质量报告、数据库入库 |
| Report Finder 财报检索下载 workflow | workflow | 按公司、年份、报告类型检索并下载交易所公告和财报 PDF |
| PostgreSQL Evidence Store | knowledge | 保存解析后的指标、表格、证据片段、页码映射和可追溯数据 |
| Milvus Legal Knowledge Base | knowledge | 法律法规向量检索库，为法务合规助手提供依据 |

## 十、KupasEval 建议配置

建议优先评测 `FinSight_analysis` 或“分析 + 核查”组合智能体，因为它最贴合“上市公司财报识别及分析场景”。

### 评测对象 1：FinSight_analysis

- 类型：`workflow`
- 输入：公司、股票代码、报告期、年报 PDF/Markdown/结构化指标
- 输出：结构化财报分析报告
- 建议维度：
  1. 财报信息抽取准确性
  2. 证据忠实度 / Groundedness
  3. 财务勾稽与计算正确性
  4. 风险识别完整性
  5. 输出结构合规性

### 评测对象 2：FinSight_factchecker

- 类型：`workflow`
- 输入：分析报告 + 原始财报证据
- 输出：核查结论、问题清单、修复建议
- 建议维度：
  1. 错误发现率
  2. 误报率控制
  3. 证据定位准确性
  4. 修复建议可执行性

### 评测对象 3：FinSight_assistant

- 类型：`chatdata`
- 输入：100 条财报问答样本
- 输出：短答案 + 引用来源
- 建议维度：
  1. 答案准确性
  2. 引用可追溯性
  3. 无幻觉率
  4. 拒答与缺失说明质量

## 十一、对外申报版一句话

FinSight 是一个面向上市公司年报的多智能体财报分析系统：通过 PDF 解析和可追溯知识库构建底座，由分析智能体生成财务诊断报告，由事实核查智能体校验数据和证据链，由持续跟踪智能体沉淀后续风险监控事项，并由法务合规智能体补充法规依据和披露风险初筛。

