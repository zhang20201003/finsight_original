# 上市公司财报 LLM 语义增强规则

本文定义 `semantic/llm/<report_id>/` 的模型增强层。该层只用于补充规则层难以稳定识别的业务变化、经营判断、风险影响、战略动作和重大事项，不替代 `semantic/facts.json`、`semantic/claims.json` 等规则抽取结果。

## 1. 输出路径

```text
companies/<company_id>/
  semantic/
    llm/
      <report_id>/
        enrichment.json
        business_profile.json
        claims.json
        risks.json
        events.json
        review_queue.json
        extraction_log.json
        raw/
          request.json
          response.json
```

全局批次索引：

```text
_meta/llm_semantic_manifest.json
```

## 2. 输入边界

模型只能读取以下规则层产物：

- `semantic/segments.json`
- `semantic/evidence_semantic.json`
- `semantic/facts.json`
- `semantic/claims.json`
- `company.json`
- `reports/<report_id>/artifact_manifest.json`，如存在

不得让模型直接扫全量 `document_full.json`。全量解析包已由 PostgreSQL 和 pdf2md results 目录承担；LLM 层只在规则层筛出的证据片段上做语义增强。

## 3. 抽取对象

优先抽取：

- `business_profile`：主营业务、产品服务、经营模式、行业位置、战略、区域、客户、研发、产能项目。
- `claims`：业务变化、经营驱动、战略进展、行业判断、研发与资本开支、客户供应链、治理和 ESG 判断。
- `risks`：市场、行业、政策、技术、财务、经营、客户供应链、海外、法律等风险及影响、缓释措施。
- `events`：重大投资、并购处置、诉讼仲裁、担保、分红、再融资、重大合同、产能建设、组织调整。
- `review_queue`：证据不足、语义冲突、模型不确定或需要人工判断的候选项。

不重复抽取：

- 已由规则层稳定计算的收入、净利润、现金流、EPS、ROE 等同比结论。
- 无证据支撑的行业常识、市场传闻、模型外部知识。

## 4. 证据要求

所有 `business_profile` 条目、`claims`、`risks`、`events` 必须同时绑定：

- 至少一个 `source_segment_ids`。
- 至少一个 `evidence_ids`。
- `confidence`：`high|medium|low`。
- `needs_review`：布尔值。

模型返回的 evidence id 或 segment id 不在输入集合中时，程序必须丢弃该绑定；若最终没有有效证据，该条不得进入正式结果，只能进入 `review_queue`。

## 5. 默认模型

默认调用项目已配置的本地 OpenAI-compatible 模型：

- Base URL：`http://127.0.0.1:8004/v1`
- Model：`Qwen3.6-35B-A3B-FP8`
- `chat_template_kwargs.enable_thinking=false`

可通过环境变量覆盖：

- `FINSIGHT_LOCAL_LLM_BASE_URL`
- `FINSIGHT_LOCAL_LLM_API_KEY`
- `FINSIGHT_LOCAL_LLM_MODEL`
- `FINSIGHT_CONFIG_DIR`

## 6. 入库原则

LLM 输出先作为增强层保存，不直接覆盖规则层事实。后续如需入 PostgreSQL，应以独立表或独立字段区分：

- `source_layer=rule`
- `source_layer=llm`
- `model`
- `prompt_version`
- `evidence_ids`
- `needs_review`

## 7. 文档跳转关系增强

Qwen3.6 可用于 `semantic/document_links.json` 的语义增强，但只能做跳转关系辅助，不抽取财务数据。

运行模式：

```bash
python3 -m wiki.wikiset.llm_semantic_enrichment --wiki-root /home/maoyd/wiki --mode document-links
```

输入边界：

- 只读取规则层已生成的 `semantic/document_links.json`、`semantic/note_links.json`、`semantic/evidence_semantic.json` 和公司元数据。
- 模型只能引用 `allowed_document_link_ids`，不得创造新节点、页码、表格编号或 evidence id。
- 模型不得返回金额、余额、同比、单位换算或任何新的数值。

输出边界：

- 输出到 `semantic/llm/<report_id>/document_links.json`。
- 只允许补充 `semantic_relation`、`target_use_case`、`should_prefer_target_for_questions`、`confidence`、`needs_review` 和简短 `reason`。
- 该逻辑适用于所有可结构化报表项目，例如应收、存货、商誉、固定资产、借款、收入成本、减值和关联方，不是商誉专用。
