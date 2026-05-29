# FinSight Legal Milvus 法规向量库

本目录说明 `finsight_legal` 法务助手调用的本机 Milvus 法规检索底座。它是法务助手区别于普通大模型问答的核心技术组件：所有法规引用、条款依据和法律意见书依据都必须优先来自本机 Milvus collection 的检索结果，而不是模型记忆。

## 当前定位

| 项目 | 当前配置 |
| --- | --- |
| Milvus 地址 | `127.0.0.1:19530` |
| Attu 管理页面 | `http://127.0.0.1:3000` |
| 默认 collection | `ic_legal_scanner` |
| collection 描述 | SIQ 法务合规专家 |
| 向量字段 | `vector` |
| 向量维度 | `1024` |
| metadata 字段 | `metadata` |
| 原文路径 | `metadata.text` |
| 来源路径 | `metadata.source_path` |
| 来源文件根目录 | `/home/maoyd/文档/全量法律` |
| CLI 入口 | `/home/maoyd/.hermes/profiles/finsight_legal/FinSight_legal` |

## 评委技术说明

法务 Milvus 底座的技术路径是“法规文件切片 -> embedding 向量化 -> Milvus 召回 -> 关键词/条款精确召回 -> RRF 融合 -> reranker 重排 -> 法务助手引用”。这条链路把法律问题回答从“模型是否记得某条法规”变成“系统是否能在本机法规库中找到可引用依据”。

| 维度 | 实现说明 |
| --- | --- |
| 技术架构 | Milvus collection + OpenAI-compatible embedding 服务 + hybrid_search CLI + reranker + Hermes 法务 Agent |
| 技术栈 | Milvus、Attu、Python CLI、Node Milvus SDK、Qwen3-VL-Embedding-2B、Qwen3-VL-Reranker-2B |
| 数据流 | 用户问题 -> embedding -> Milvus 向量召回 -> 关键词/条款号召回 -> 相邻 chunk 补召回 -> RRF/权重融合 -> reranker 重排 -> `source_path/chunk_index/text` |
| 算法模型 | 1024 维 embedding、向量相似度、关键词过滤、条款号精确匹配、query classification、RRF、reranker 二次排序 |
| 创新性 | 法务意见引用本机法规库，可回到法规文件、chunk 和原文片段，避免凭模型记忆编造法条 |
| 技术难度 | 上市公司治理/信披/交易合规与通用民商事问题混合，需要在语义召回、关键词召回和条款精确召回之间平衡 |
| 完成度 | `status/collections/schema/sample/search/hybrid_search/benchmark` CLI 已具备，法务助手和前端 `/legal` 已接入 |
| 商业价值 | 支持企业私有法规库、合规初筛、法规依据检索和法律意见书初稿生产 |

## 模型配置

默认本地模型配置写在 profile `.env` 中，README 只记录模型和接口类型，不记录任何 API key。

```text
LEGAL_EMBEDDING_API_URL=http://127.0.0.1:8013/v1
LEGAL_EMBEDDING_MODEL=Qwen3-VL-Embedding-2B
LEGAL_RERANKER_API_URL=http://127.0.0.1:8001/v1
LEGAL_RERANKER_MODEL=Qwen3-VL-Reranker-2B
LEGAL_MILVUS_DIM=1024
```

关键要求：

- embedding 服务必须返回 `1024` 维向量，否则 CLI 会报维度不匹配。
- embedding 接口按 OpenAI-compatible `/embeddings` 调用。
- reranker 接口按 OpenAI-compatible `/rerank` 调用。
- reranker 不可用时，`hybrid_search` 仍可使用预排序结果；正式法律意见书建议使用 reranker。

## Collection Schema 关注点

`ic_legal_scanner` 的检索结果至少需要保留以下字段：

| 字段 | 作用 |
| --- | --- |
| `id` | Milvus 记录 ID |
| `project_tag` | 导入批次或项目标记 |
| `vector` | 1024 维法规片段向量 |
| `metadata.source` | 来源文件名 |
| `metadata.source_path` | 本地法规文件路径 |
| `metadata.chunk_index` | 当前片段序号 |
| `metadata.total_chunks` | 同一来源文件总片段数 |
| `metadata.text` | 法规原文片段 |

法务助手输出引用时必须至少保留：

```text
[N] source=<法规名称>, source_path=<Milvus metadata.source_path>, chunk_index=<Milvus chunk_index>, quote="<原文片段>"
```

## hybrid_search 流程

默认检索命令：

```bash
/home/maoyd/.hermes/profiles/finsight_legal/FinSight_legal hybrid_search "上市公司关联交易披露要求" --top-k 12
```

内部流程：

```text
用户问题
  -> query classification 判断治理/信披/交易/处罚/专项合规/精确法条/通用法律场景
  -> embedding 服务生成 1024 维查询向量
  -> Milvus 向量召回
  -> 来源过滤向量召回
  -> JSON/metadata 关键词召回
  -> 法规简称和同义词扩展
  -> 条款号精确召回，例如“公司法第15条”
  -> 相邻 chunk 补召回，避免截断上下文
  -> RRF 融合多路候选
  -> 来源 profile、精确条款命中、source_boost 和错配来源降权
  -> reranker 二次重排
  -> 返回 source_path / chunk_index / text / score
```

`hybrid_search` 优先于简单 `search`。简单 `search` 只适合检查 embedding 和 Milvus 是否联通；正式法务问答、合规分析和法律意见书应默认使用 `hybrid_search`。

## Query Classification

CLI 会按关键词粗分问题类型，并对不同类型采用不同权重：

| 类型 | 典型问题 | 权重倾向 |
| --- | --- | --- |
| `governance` | 董事会、股东大会、独立董事、董监高义务 | 向量 + 关键词均衡 |
| `disclosure` | 定期报告、临时公告、重大遗漏、虚假记载 | 更重关键词和法规来源 |
| `transaction` | 关联交易、重组、收购、再融资、募集资金 | 向量 + 资本市场来源 boost |
| `enforcement` | 处罚、监管函、退市、诉讼仲裁 | 关键词、RRF 和责任条款 |
| `compliance` | 内控、数据安全、个人信息、ESG、环保 | 向量召回优先 |
| `law` | 指定法规名称或第几条 | 条款号精确召回优先 |
| `default` | 普通民商事、劳动、合同、侵权等 | 综合语义召回 |

这种分类不是最终法律判断，只用于改善召回排序。最终回答仍必须读取检索结果原文并结合用户事实分析。

## CLI 常用命令

```bash
cd /home/maoyd/.hermes/profiles/finsight_legal

./FinSight_legal status
./FinSight_legal collections
./FinSight_legal schema
./FinSight_legal sample --limit 3

./FinSight_legal search "公司法 独立董事 任期" --top-k 8
./FinSight_legal hybrid_search "公司法 对外投资 授权 董事会 经理" --top-k 12
./FinSight_legal hybrid_search "合同解除后违约金怎么处理" --top-k 12
./FinSight_legal benchmark --max-cases 4
```

输出 JSON 中的关键字段：

| 字段 | 说明 |
| --- | --- |
| `query_type` | query classification 结果 |
| `collection` | 使用的 Milvus collection |
| `vector_hits` | 向量召回数量 |
| `keyword_hits` | 关键词召回数量 |
| `exact_article_hits` | 条款号精确召回数量 |
| `rerank_enabled` | 是否启用 reranker |
| `results[].source_path` | 法规来源路径 |
| `results[].chunk_index` | 片段序号 |
| `results[].text` | 可引用法规原文片段 |
| `results[].vector_score` | 向量分数 |
| `results[].keyword_score` | 关键词分数 |
| `results[].rrf_score` | 融合分数 |
| `results[].rerank_score` | 重排分数 |

## 法务助手调用规则

法务助手的 `SOUL.md` 和引用契约要求：

1. 法规问题必须优先调用 `FinSight_legal hybrid_search "<查询>" --top-k 12`。
2. 不得仅凭训练数据或模型记忆引用法条。
3. Milvus 检索结果与模型记忆冲突时，以 Milvus 为准。
4. 检索不到足够依据时，必须写明“本机 Milvus 法律库未检索到足够依据”。
5. 法律意见书必须保留 `source_path`、`chunk_index` 和短引用片段。

## 安全与边界

- 不在 README、报告或对话中写入 API key、数据库密码或完整密钥。
- 不把 Milvus 检索结果包装成最终律师意见；正式结论仍需执业律师复核。
- 不承诺诉讼结果、处罚结果或监管结论。
- 不用未检索到的法条补写引用。
- 如果问题涉及地域、时间、主体、行业或交易结构，应要求用户补充事实。

## 与其他 README 的关系

| README | 关系 |
| --- | --- |
| `/home/maoyd/.hermes/profiles/finsight_legal/README.md` | 法务助手总说明，链接本 Milvus README |
| `/home/maoyd/.hermes/profiles/finsight_legal/SOUL.md` | Agent 运行时强制规则 |
| `/home/maoyd/.hermes/profiles/finsight_legal/rules/citation_contract.md` | 法规引用格式和证据不足处理 |
| `/home/maoyd/.hermes/profiles/finsight_legal/templates/legal_opinion_v1.md` | 法律意见书模板 |
| `/home/maoyd/finsight/README.md` | FinSight 总览，只保留 Milvus 法规库入口和简要说明 |
