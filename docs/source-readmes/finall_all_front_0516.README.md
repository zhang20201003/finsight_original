# finall_all_front_0516 目录说明

这个目录承载当前主前端和历史模板。真正运行中的 FinSight 主前端位于：

```text
/home/maoyd/finsight/finall_all_front_0516/front
```

## 当前检查结论

检查时间：2026-05-29。`front/` 是当前 5173 工作台源码和运行目录；`fron_template/` 是历史模板/参考目录，不参与当前 Vite 构建。

当前决赛演示和评委体验应优先进入：

```text
http://127.0.0.1:5173
```

本目录对评分维度的贡献集中在完成度和商业价值：它把底层多个后端和五个 Hermes 智能体收束成统一 UI，减少评委体验成本。

## 评委技术说明

`finall_all_front_0516/` 是前端交付边界目录：`front/` 承载当前 React/Vite 主工作台，`fron_template/` 保留早期 HTML 模板和设计参考。评审时应把本目录理解为“用户体验整合层”，它把下载、解析、证据复核、报告查看和五个业务 Agent 放进同一个导航体系。

| 关注点 | 当前实现 |
| --- | --- |
| 技术架构 | `front/` 使用 React 单页应用，Vite 代理转发到聚合后端、PDF 下载服务和 PDF 解析服务 |
| 技术栈 | React、TypeScript、Vite、Tailwind CSS、lucide-react、recharts |
| 数据流 | 页面不直接访问文件系统；所有数据通过 `/api/wiki`、`/api/workflow`、`/pdfapi`、`/api/<agent>/chat` 等接口获取 |
| 算法模型 | 本目录不承载财务算法本体，而是通过页面和代理把 PDF 解析算法、Agent 模型和法规检索模型呈现给用户 |
| 创新性 | 用统一工作台表达“下载-解析-分析-核查-跟踪-法务”完整研究流程，而不是多个脚本拼接 |
| 完成度 | 当前演示入口清晰，历史模板被隔离，不会混淆主 UI 路径 |

## 目录

```text
finall_all_front_0516/
  front/           当前主 React + Vite 前端
  fron_template/   历史模板/参考目录
```

## 当前主前端

进入 `front/` 启动：

```bash
cd /home/maoyd/finsight/finall_all_front_0516/front
npm install
npm run dev -- --host 0.0.0.0 --port 5173
```

详细说明见：

```text
front/README.md
```

## 注意

项目根目录还有一个 `front/`，那是旧单页聊天 HTML。当前工作台页面、法务合规页、专业 agent 头像和 Vite 代理配置都在本目录的 `front/` 下。
