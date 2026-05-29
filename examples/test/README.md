# test 目录说明

本目录目前是一个独立的 Python 占位包，不是当前前后端的完整测试体系。

## 当前检查结论

检查时间：2026-05-29。当前真实验证分散在各功能模块中，`test/` 暂未承载主项目端到端测试。决赛材料中如需说明“测试与验证”，应优先引用：

- `pdf2md_web/tests/`：PDF 解析、运行路径、页码标记和财务抽取相关测试。
- `report-finder-service/tests/`：下载服务 API、巨潮适配器、解析和下载逻辑测试。
- `backend/tests/`：Agent 输出循环检测、历史清理和长任务保护相关测试。
- `eval_datasets/`：100 条 KupasEval 自评测语料。
- 运行健康检查：`/api/system/status`、`/health`、`/api/health` 和五个 Hermes `/health`。
- 前端构建/静态检查：`npm run build`、`npm run lint`。

从评分维度看，当前测试材料对“完成度”和“技术难度”最关键；后续若要进一步增强可信度，应把 smoke、后端 API pytest 和前端 Playwright 统一纳入本目录。

## 评委技术说明

当前测试体系分布在各功能模块中，符合项目现阶段“多服务系统”的形态。评审时可把测试证据分成三类：服务健康检查证明系统可运行，单元测试证明关键算法可复现，KupasEval 语料证明业务回答可批量评测。

| 验证层 | 当前材料 | 覆盖内容 |
| --- | --- | --- |
| 技术架构 | 分布式测试材料 + 健康检查 + 业务评测语料，后续可收束到统一 smoke/pytest/Playwright 入口 | 贴合当前多服务系统形态 |
| 技术栈 | pytest、curl/HTTP health check、KupasEval、前端 build/lint、未来 Playwright | 覆盖单元、接口、端到端和业务评测 |
| 服务级验证 | `/health`、`/api/health`、`/api/system/status`、五个 Hermes `/health` | 多服务可用性、端口、下游依赖 |
| 算法级验证 | `pdf2md_web/tests/`、`backend/tests/test_agent_chat_runtime_loops.py` | PDF 页码标记、财务抽取、运行路径、智能体循环防护 |
| 接口级验证 | report-finder-service 测试、聚合后端 API smoke 建议 | 公告下载、Wiki 列表、聊天 session、工作流状态 |
| 业务级验证 | `eval_datasets/` 100 条 KupasEval 样本 | 财务指标、证据忠实度、风险识别、跟踪事项 |
| 商业价值 | 用自动化和半自动化检查降低金融报告错引、幻觉和服务不可用风险 | 提升交付可信度 |

后续若把本目录升级为统一测试入口，建议保持同一条主线：先检查服务健康，再检查解析和证据产物，再检查报告/Agent 输出，最后跑评测样本。这样测试路径与真实业务数据流一致，评委也更容易理解每个测试对应的业务风险。

当前文件：

```text
test/
  pyproject.toml
  uv.lock
  main.py
  README.md
```

`main.py` 只输出：

```text
Hello from test!
```

## 运行

```bash
cd /home/maoyd/finsight/test
uv run python main.py
```

## 当前测试分布

真实业务测试分散在其他项目/模块中：

| 位置 | 说明 |
| --- | --- |
| `/home/maoyd/report-finder-service/tests` | PDF 下载服务的单元测试和接口测试 |
| `/home/maoyd/finsight/pdf2md_web/tests` | PDF 解析服务的质量、路径和财务抽取相关测试 |
| `/home/maoyd/finsight/backend/tests` | Agent 聊天运行时循环检测、历史清理和保护逻辑测试 |
| `/home/maoyd/finsight/finall_all_front_0516/front` | 当前以 TypeScript build 和 ESLint 为主 |

## 建议补齐方向

后续若要把本目录建设为主项目测试入口，建议按以下结构扩展：

```text
test/
  backend/
    test_chat_routes.py
    test_wiki_routes.py
    test_downloads_routes.py
    test_workflow_routes.py
  frontend/
    playwright/
      test_navigation.spec.ts
      test_agent_chat.spec.ts
  smoke/
    check_services.py
```

优先测试项：

1. 聚合后端 `/health`、`/api/wiki/companies/list`、`/api/system/status`。
2. 五个聊天前缀的 history/session/active 接口是否结构一致。
3. Agent 长输出、工具失败和逐页扫描循环是否会被停止或清理。
4. Vite 代理是否把 `/api/v1/*` 转发到 `8000`，把 `/pdfapi/*` 转发到 `5000`。
5. `/analysis`、`/verify`、`/tracking`、`/legal` 四个报告页是否能用统一 `ReportViewer` 加载 HTML。
6. 当前确认版 agent 头像资源是否存在。
