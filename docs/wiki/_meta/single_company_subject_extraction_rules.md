# 单个上市公司主体信息抽取规则

本文定义 wiki 在公司级报告内部进一步抽取“事实、关系、主题片段、可审计观点”的规则。目标是让 Hermes 或其他智能体分析单家公司时，不必盲读完整年报，而是先读取可检索、可溯源、可校验的公司主体档案。

## 1. 当前资料形态

本次扫描对象为 `/home/maoyd/wiki` 重构后的 167 家公司。

- 行业模板：general 78 家、bank 47 家、securities 36 家、insurance 6 家。
- 每份报告正文约 3,416 到 16,338 行，中位数约 7,283 行。
- 每份报告表格约 194 到 1,002 张，中位数约 362 张。
- 所有报告均已包含核心财务表：主要会计数据、主要财务指标、非经常性损益、资产负债表、利润表、现金流量表、所有者权益变动表。
- 现有证据层已覆盖三大表指标，包含 `task_id`、`md_line`、`pdf_page_number`、`table_index`、pdf2md_web 打开 URL。

这说明下一层抽取不能依赖固定标题或全文搜索，而应以“结构化锚点 + 原文片段 + 表格证据 + PDF 回溯”为基本单元。

## 2. 推荐新增目录

每家公司保留现有结构，并新增 `semantic/` 目录：

```text
companies/<company_id>/
  semantic/
    subject_profile.json
    segments.json
    facts.json
    relations.json
    note_links.json
    document_links.json
    claims.json
    retrieval_index.json
    extraction_log.json
```

各文件职责：

- `subject_profile.json`：公司主体画像，统一公司身份、行业、业务、组织、资本市场身份。
- `segments.json`：报告片段索引，按章节、主题、页码、表格、图片组织。
- `facts.json`：可直接引用的原子事实。
- `relations.json`：事实之间的关系图谱。
- `note_links.json`：财务报表项目与附注标题、附注页码、附注行号的对应索引。
- `document_links.json`：通用文档跳转图，保存“报表项目 -> 附注 -> 同节表格”的可审计路径；适用于应收、存货、商誉、固定资产、借款、收入成本、减值、关联方等所有可结构化报表项目，不做数值抽取。
- `claims.json`：可用于分析报告的中间判断，每条必须绑定证据。
- `retrieval_index.json`：给智能体的轻量入口，回答“分析某个问题应先读哪里”。
- `extraction_log.json`：抽取版本、规则版本、输入文件哈希、异常和人工复核项。

## 3. 数据源优先级

同一个信息若多个来源冲突，按以下优先级选择：

1. `metrics/*.json` 与 `evidence/evidence_index.json`
   已归一化、带校验的财务指标优先。
2. `reports/<report_id>/report.json`
   表格索引、报告元信息、质量摘要、PDF URL 模板优先。
3. `reports/<report_id>/document_full.json`
   用于读取 `content_list_enhanced`、`financial_data`、`financial_checks`、图片语义块、目录和页码。
4. `reports/<report_id>/report.md`
   用于抽取正文事实、上下文、管理层解释和段落证据。
5. 原始 pdf2md_web artifact URL
   仅作为审计回溯，不在 wiki 侧重复渲染 PDF 页面。

不得从无证据的模型总结中直接生成事实。模型可用于候选抽取，但入库前必须绑定原文、表格或 PDF 页面。

## 4. 证据对象标准

所有 `facts`、`relations`、`claims` 都必须至少绑定一个 evidence 对象。

```json
{
  "evidence_id": "ev_002594_2025_000001",
  "company_id": "002594-比亚迪",
  "report_id": "2025-annual",
  "source_type": "text|table|metric|image|pdf_page",
  "source_file": "reports/2025-annual/report.md",
  "md_line_start": 206,
  "md_line_end": 260,
  "pdf_page_number": 13,
  "table_index": null,
  "image_path": null,
  "bbox": null,
  "quote": "短摘录，最长不超过 120 字",
  "open_pdf_page_url": "/api/pdf_page/{task_id}/{page_number}",
  "open_source_page_url": "/api/source/{task_id}/page/{page_number}",
  "open_source_table_url": "/api/source/{task_id}/table/{table_index}",
  "confidence": "high|medium|low",
  "needs_review": false
}
```

规则：

- 财务数字必须优先引用 `metric` 或 `table` evidence。
- 业务、风险、治理、战略可以引用 `text` evidence。
- 图表、架构图、产品图、业务地图引用 `image` evidence，同时保留图片路径和原 PDF 页。
- 无页码但有 `md_line` 的证据可以入库，但 `confidence` 最高只能为 `medium`。
- 无 `md_line`、无页码、无表格索引的信息不得进入 `facts` 或 `claims`。

## 5. subject_profile 抽取规则

`subject_profile.json` 描述“这家公司是谁、做什么、以什么结构经营”。

必抽字段：

- `identity`：股票代码、交易所、简称、全称、英文名、A/H/B 股代码、报告期。
- `business_scope`：主营业务描述、主要产品或服务、经营模式。
- `industry_context`：所处行业、行业周期、监管环境、竞争格局。
- `strategy`：战略定位、年度经营方针、中长期目标。
- `organization`：重要子公司、分支机构、业务单元、地区布局。
- `capital_market`：股本、股东、分红、债券、上市地。
- `audit_and_governance`：审计意见、董事会声明、内部控制、治理结构。

行业差异：

- general：重点抽产品线、产能、销量、客户、供应链、研发、资本开支。
- bank：重点抽贷款、存款、净息差、资产质量、资本充足率、拨备、零售/公司/金融市场业务。
- securities：重点抽财富管理、机构服务、投资交易、投行、资管、资本中介、风险控制指标。
- insurance：重点抽寿险、财险、健康险、投资资产、内含价值、偿付能力、综合金融/养老医疗生态。

## 6. segments 抽取规则

`segments.json` 是报告内部的主题导航。每个 segment 是一段可直接喂给智能体的上下文。

推荐 segment 类型：

- `company_profile`
- `key_financials`
- `management_discussion`
- `business_overview`
- `industry_analysis`
- `segment_performance`
- `product_service`
- `region_market`
- `customer_supplier`
- `rd_innovation`
- `capex_projects`
- `risk_factors`
- `corporate_governance`
- `shareholders`
- `dividend`
- `major_events`
- `financial_statements`
- `notes_to_financials`
- `esg_social_responsibility`

每个 segment 结构：

```json
{
  "segment_id": "seg_002594_2025_business_001",
  "segment_type": "business_overview",
  "title": "报告期内公司从事的主要业务",
  "summary": "不超过 200 字的事实性摘要",
  "keywords": ["新能源汽车", "动力电池"],
  "md_line_start": 206,
  "md_line_end": 260,
  "pdf_page_start": 13,
  "pdf_page_end": 15,
  "tables": [12, 13],
  "images": [],
  "evidence_ids": ["ev_..."],
  "importance": "high|medium|low"
}
```

分段原则：

- 先用目录、标题、表格位置和页码确定边界。
- 同一主题超过 1,500 中文字应拆成多个 segment。
- 表格密集区域应单独成段，避免正文摘要掩盖表格。
- 管理层讨论与财务报表附注必须分开。

## 7. facts 抽取规则

`facts.json` 只存“可核验的原子事实”，不存综合判断。

推荐 fact 类型：

- `identity_fact`：公司名称、证券代码、注册地址、办公地址、联系方式。
- `business_fact`：主营业务、产品、服务、经营模式。
- `financial_metric_fact`：收入、利润、资产、负债、现金流、每股指标。
- `operating_metric_fact`：销量、产量、产能、客户数、网点数、贷款余额、保费收入等。
- `segment_metric_fact`：按业务、地区、产品、客户类型拆分的收入、成本、毛利率。
- `organization_fact`：子公司、分公司、营业部、分支机构、持股比例。
- `governance_fact`：董事、高管、审计机构、审计意见、内控结论。
- `risk_fact`：风险类型、触发因素、影响对象、缓释措施。
- `event_fact`：重大投资、收购处置、诉讼仲裁、担保、关联交易、分红。
- `rd_fact`：研发投入、研发人员、专利、项目进展。

事实结构：

```json
{
  "fact_id": "fact_002594_2025_000001",
  "fact_type": "business_fact",
  "subject": {
    "type": "company|segment|product|subsidiary|project|person|risk",
    "id": "company:002594",
    "name": "比亚迪股份有限公司"
  },
  "predicate": "engages_in|owns|reported|located_in|increased|decreased|faces|plans",
  "object": {
    "type": "text|number|entity",
    "name": "新能源汽车业务"
  },
  "value": null,
  "unit": null,
  "period": "2025",
  "dimensions": {
    "scope": "consolidated",
    "business_segment": null,
    "region": null
  },
  "evidence_ids": ["ev_..."],
  "confidence": "high",
  "needs_review": false
}
```

入库限制：

- 事实必须可被一句原文、一个表格单元或一个已验证指标证明。
- 数字必须保留 `raw_value`、`normalized_value`、`unit`、`period`。
- 事实不能混入“显著、领先、强劲、优秀”等无证据评价词，除非原文就是公司表述，并标记 `source_tone: company_disclosure`。

## 8. relations 抽取规则

`relations.json` 用于建立单家公司内部知识图谱。

推荐关系：

- `company -> operates_business -> business_segment`
- `business_segment -> includes_product -> product`
- `business_segment -> generated_metric -> financial_metric`
- `company -> owns -> subsidiary`
- `subsidiary -> located_in -> region`
- `project -> belongs_to -> business_segment`
- `risk -> affects -> metric_or_business`
- `strategy -> targets -> business_or_metric`
- `event -> impacts -> company_or_metric`
- `metric_change -> explained_by -> management_explanation`

关系结构：

```json
{
  "relation_id": "rel_002594_2025_000001",
  "relation_type": "business_segment_generated_metric",
  "source_entity_id": "segment:auto",
  "source_entity_name": "汽车及电池业务",
  "target_entity_id": "metric:operating_revenue",
  "target_entity_name": "营业收入",
  "period": "2025",
  "properties": {
    "value": 123.45,
    "unit": "亿元",
    "direction": "increase|decrease|flat|unknown"
  },
  "evidence_ids": ["ev_..."],
  "confidence": "high",
  "needs_review": false
}
```

关系抽取应优先来自表格和明确句式。仅凭相邻段落推断出的关系，`confidence` 最高为 `medium`，且必须写入 `inference_reason`。

## 9. claims 抽取规则

`claims.json` 存放可用于最终分析报告的中间判断。它不是事实库，而是“有证据的分析积木”。

claim 类型：

- `performance_claim`：经营表现判断。
- `growth_driver_claim`：增长或下滑原因。
- `profitability_claim`：盈利能力变化。
- `cashflow_claim`：现金流质量。
- `balance_sheet_claim`：资产负债结构。
- `risk_claim`：风险暴露或风险缓释。
- `strategy_claim`：战略执行情况。
- `governance_claim`：治理、分红、内控、审计。
- `industry_position_claim`：行业地位或竞争力。

claim 结构：

```json
{
  "claim_id": "claim_002594_2025_000001",
  "claim_type": "growth_driver_claim",
  "statement": "公司的收入增长主要由某业务板块拉动。",
  "stance": "positive|negative|neutral|mixed",
  "strength": "strong|moderate|weak",
  "supporting_facts": ["fact_..."],
  "contradicting_facts": [],
  "evidence_ids": ["ev_..."],
  "calculation": {
    "formula": null,
    "inputs": []
  },
  "confidence": "medium",
  "needs_review": false
}
```

claim 入库要求：

- 至少 2 个事实或 1 个事实 + 1 个管理层解释支持。
- 涉及财务变化时必须包含同比、结构占比或勾稽校验中的至少一种。
- 不允许只有“公司称”“管理层认为”就生成投资判断。
- 若证据之间冲突，必须列入 `contradicting_facts`，不得静默选择。

## 10. note_links 抽取规则

`note_links.json` 是财务报表审计和深度分析的附注导航层。来源为 `document_full.json` 中的 `content_list_enhanced.financial_note_links.links`。

每条链接必须保留：

- 报表项目名称、报表行号、报表 `table_index`、报表 PDF 页码。
- 附注编号、附注标题、附注行号、附注 PDF 页码。
- 匹配方法、置信度、金额校验状态。
- 报表页、报表表格、附注页的 pdf2md_web 打开 URL。

推荐结构：

```json
{
  "note_link_id": "note_002594_2025_annual_00001",
  "statement": {
    "item": "货币资金",
    "line": 3012,
    "table_index": 108,
    "pdf_page_number": 123
  },
  "note": {
    "ref": "七、1",
    "title": "货币资金",
    "line": 3762,
    "pdf_page_number": 128
  },
  "linkage": {
    "method": "statement_note_ref_to_note_title",
    "confidence": "medium",
    "amount_check": {
      "status": "verified|unverified|no_statement_amount",
      "confidence": "high|medium|low"
    }
  },
  "evidence_ids": ["ev_..."]
}
```

智能体审计资产、负债、收入、成本、应收、存货、商誉、金融工具、借款、减值、关联方等项目时，应优先读取 `document_links.json`；若该文件缺失，再退回 `note_links.json`。该逻辑不是商誉专用，所有“主表项目需要跳到附注明细/构成/减值/变动/账龄/前五名”等问题都使用同一跳转图。

## 10.1 document_links 抽取规则

`document_links.json` 在 `note_links.json` 的基础上生成，不替代原始附注对应关系。规则层先确定性建立候选边：

- `statement_item_to_note`：主表项目跳到附注标题。
- `note_to_table`：附注标题跳到同一附注节内的表格。
- `statement_item_to_note_table`：主表项目经附注跳到具体附注表格。

表格窗口必须限制在当前附注节内：从当前附注标题行开始，到下一个同级编号附注标题前结束。不得把后续附注的表格连到当前报表项目。

`semantic_relation` 用于表达跳转用途，只描述文档关系，不抽取金额：

- `main_statement_to_note`：主表项目到附注说明。
- `composition_detail`：构成、明细、分类、前五名等披露。
- `impairment_detail`：坏账准备、跌价准备、商誉减值准备、资产减值等披露。
- `movement_detail`：期初、本期增加、本期减少、期末余额等变动表。
- `detail_disclosure`：其他同节说明表。

LLM/Qwen3.6 只能在规则层候选边上补充或确认 `semantic_relation`、`target_use_case`、`confidence` 和复核原因；不得生成新的页码、表格编号、证据 ID、金额或余额。

## 11. retrieval_index 规则

`retrieval_index.json` 是智能体优先读取入口。

建议结构：

```json
{
  "schema_version": 1,
  "company_id": "002594-比亚迪",
  "primary_report_id": "2025-annual",
  "topics": [
    {
      "topic": "主营业务",
      "query_aliases": ["业务结构", "产品线", "经营模式"],
      "priority_files": [
        "semantic/subject_profile.json",
        "semantic/segments.json",
        "semantic/facts.json"
      ],
      "segment_ids": ["seg_..."],
      "fact_ids": ["fact_..."],
      "claim_ids": [],
      "evidence_ids": ["ev_..."]
    }
  ],
  "metric_aliases": {
    "营业收入": ["operating_revenue", "收入", "营收"],
    "归母净利润": ["parent_net_profit", "净利润"]
  },
  "audit_entrypoints": {
    "report_md": "reports/2025-annual/report.md",
    "document_full": "reports/2025-annual/document_full.json",
    "pdf_page_url_template": "/api/pdf_page/{task_id}/{page_number}"
  }
}
```

智能体回答问题时应按顺序读取：

1. `retrieval_index.json`
2. 与问题相关的 `facts.json` / `claims.json`
3. 必要的 `segments.json`
4. `evidence_index.json` 或原始 `report.md`
5. 必要时打开 pdf2md_web 页面进行审计

## 12. 财务与非财务的交叉规则

高质量分析报告需要把财务指标和业务解释连接起来。推荐建立以下交叉关系：

- 收入变化 -> 业务板块/产品/地区变化。
- 毛利率变化 -> 产品结构/成本/价格/产能利用率。
- 现金流变化 -> 应收、存货、合同负债、资本开支。
- 资产负债率变化 -> 借款、应付、租赁、金融资产、资本补充。
- 研发投入 -> 新产品/技术路线/专利/商业化进度。
- 风险因素 -> 已受影响的指标或潜在影响指标。
- 战略目标 -> 年度动作 -> 财务或经营结果。

交叉关系必须同时绑定财务 evidence 和文本 evidence，不能只靠模型推理。

## 13. 审计与质量控制

每次抽取完成后生成 `extraction_log.json`：

```json
{
  "schema_version": 1,
  "rule_version": "single_company_subject_rules_v1",
  "generated_at": "ISO-8601",
  "inputs": {
    "report_md_sha256": "...",
    "document_full_sha256": "...",
    "report_json_sha256": "..."
  },
  "counts": {
    "segments": 0,
    "facts": 0,
    "relations": 0,
    "claims": 0,
    "evidence": 0
  },
  "quality": {
    "facts_with_evidence_ratio": 1.0,
    "claims_with_multiple_support_ratio": 1.0,
    "numeric_facts_with_metric_source_ratio": 1.0
  },
  "warnings": [],
  "manual_review_required": []
}
```

硬性质量门槛：

- `facts_with_evidence_ratio` 必须为 1.0。
- `claims_with_evidence_ratio` 必须为 1.0。
- 财务数字若未关联 `metrics` 或 `table_index`，必须标记 `needs_review=true`。
- PDF 页码缺失的关键事实必须进入人工复核清单。
- 同一事实多来源数值不一致时，不覆盖旧值，生成冲突记录。

## 14. 实施顺序

建议分三步实现：

1. 结构层：生成 `segments.json`、`retrieval_index.json`。
   先让智能体能快速定位章节、表格、页码。
2. 事实层：生成 `subject_profile.json`、`facts.json`、`relations.json`。
   优先抽公司身份、业务结构、核心经营指标、子公司、风险、治理。
3. 分析层：生成 `claims.json`。
   将财务变化、业务解释、风险、战略执行连接为可写报告的分析积木。

第一阶段可以完全规则化完成；第二阶段采用规则 + LLM 候选抽取 + 证据校验；第三阶段必须使用指标计算和多证据校验。

## 15. 不应进入语义层的内容

- 无证据的模型总结。
- 纯装饰性图片。
- 目录页重复条目。
- 页眉、页脚、免责声明模板，除非用于审计意见或重大风险提示。
- 无法定位到报告行号、页码、表格或图片的孤立结论。
- 跨公司排名或外部市场数据，除非后续单独建设外部数据源并绑定来源。
