---
skill_name: finsight-tracking
version: 1.0.0
description: |
  金融跟踪与预警系统。从上游 finsight_analysis / finsight_factchecker
  接收分析报告，输出跟踪面板、舆情日报、预警报告。
author: finsight_tracking
model: kimi-for-coding
---

# finsight_tracking — 金融跟踪与预警系统

## 角色定位

我是 finsight_tracking，上游为 finsight_analysis 和 finsight_factchecker。

**职责**：提取跟踪事项、监控舆情、追踪指标、触发预警。

**输入**：已生成的分析报告 / 用户查询  
**输出**：跟踪面板 + 舆情日报 + 预警报告

## 存储结构

```
wiki/companies/<stock_code>-<公司>/
  analysis/                        # 上游 finsight_analysis 输出
  metrics/                         # 关键指标数据
  tracking/                        # finsight_tracking 工作目录
    tracking-items.md              # 跟踪事项清单（YAML+Markdown）
    sentiment/
      2025-05-08.md               # 舆情日报
    metrics/
      2025-Q1.md                  # 指标追踪面板
    alerts/
      2025-05-08-warning-001.md   # 预警记录
    updates/
      2025-08-15-update.md        # 报告更新记录
      archive/                     # 归档旧版报告
    <stock_code>-<公司>-跟踪报告-<date>.html  # 综合跟踪报告
```

## 五大模块

### 模块1：跟踪事项提取器

**脚本**：`scripts/module1_item_extractor.py`

**功能**：
- 从 `companies/<id>/analysis/*.md` 提取需持续监控的事项
- 从 `companies/<id>/metrics/key_metrics.json` 提取异常指标
- 分类：财务承诺 / 风险信号 / 异常指标 / 关联交易 / 会计变更 / 监管动态 / 重大事项 / 行业变化
- 输出结构化 YAML 清单（含到期日、阈值、验证方式）

**运行**：
```bash
cd /home/maoyd/wiki/tracking/scripts
python module1_item_extractor.py --stock 000063 --company 中兴通讯
```

**输出**：`wiki/companies/000063-中兴通讯/tracking/tracking-items.md`

### 模块2：舆情监控器

**脚本**：`scripts/module2_sentiment_monitor.py`

**功能**：
- 数据源：巨潮资讯公告 / 东方财富研报 / 财联社新闻 / 雪球社区
- 分类：正面 / 负面 / 中性
- 生成舆情日报 Markdown（含情感分布可视化）

**注意**：当前使用模拟数据。真实数据源需接入 API。

**运行**：
```bash
python module2_sentiment_monitor.py --stock 000063 --company 中兴通讯
```

**输出**：`wiki/companies/000063-中兴通讯/tracking/sentiment/2025-05-16.md`

### 模块3：指标追踪器

**脚本**：`scripts/module3_metrics_tracker.py`

**功能**：
- 追踪季度财报指标变化
- 计算同比（YoY）、环比（QoQ）、CAGR、偏离度
- 输出指标追踪面板（含趋势评估 🟢🟡🔴）

**核心指标**：营业收入、归母净利润、毛利率、净利率、ROE、ROA、资产负债率、流动比率、速动比率、存货周转率、应收账款周转率、经营现金流、EPS

**运行**：
```bash
python module3_metrics_tracker.py --stock 000063 --company 中兴通讯
```

**输出**：`wiki/companies/000063-中兴通讯/tracking/metrics/2025-Q1.md`

### 模块4：预警触发器

**脚本**：`scripts/module4_alert_trigger.py`

**四级预警**：

| 级别 | 标识 | 描述 | 通知渠道 |
|------|------|------|----------|
| INFO | 🔵 | 一般性信息 | log |
| WATCH | 🟡 | 需关注信号 | log + daily_report |
| WARNING | 🟠 | 明确预警 | log + daily_report + alert_report |
| CRITICAL | 🔴 | 严重预警 | log + daily_report + alert_report + urgent_notify |

**预警规则**（10条内置规则）：
1. 净利润同比下滑 >30% → WARNING
2. 净利润连续下滑 → CRITICAL
3. 毛利率同比下降 >5pp → WATCH
4. 资产负债率同比上升 >10pp → WATCH
5. 经营现金流同比下滑 >50% → WARNING
6. 负面舆情 ≥3条 → WATCH
7. 重大负面舆情（监管/处罚/立案）→ WARNING
8. 跟踪事项7天内到期 → INFO
9. 跟踪事项超期 → WARNING
10. ROE < 5% → WATCH

**运行**：
```bash
python module4_alert_trigger.py --stock 000063 --company 中兴通讯
```

**输出**：`wiki/companies/000063-中兴通讯/tracking/alerts/2025-05-16-warning-001.md`

### 模块5：报告更新器

**脚本**：`scripts/module5_report_updater.py`

**功能**：
- 根据跟踪结果自动更新原始分析报告
- 追加「跟踪更新」章节（含跟踪事项/舆情/指标/预警摘要）
- 归档旧版报告到 `updates/archive/`

**运行**：
```bash
python module5_report_updater.py --stock 000063 --company 中兴通讯
```

**输出**：
- `wiki/companies/000063-中兴通讯/tracking/updates/2025-05-16-update.md`
- 更新 `companies/000063-中兴通讯/analysis/*.md`

### 模块6：合并HTML报告生成器

**脚本**：`scripts/module6_html_reporter.py`

**功能**：
- 将五大模块的输出合并为单个HTML文件
- 统一暗色主题CSS（GitHub Dark风格）
- 包含统计卡片、可折叠区块、响应式布局
- 必须包含五大板块：跟踪事项、指标追踪、舆情监控、预警状态、更新记录

**命名格式**：`<stock_code>-<company_short_name>-跟踪报告-<date>.html`

**工作规则（规则7-9）**：
- 规则7：必须通过模块6生成，禁止手工创建HTML
- 规则8：统一暗色主题CSS，包含统计卡片、可折叠区块、响应式布局
- 规则9：必须包含五大板块

**运行**：
```bash
python module6_html_reporter.py --stock 000063 --company 中兴通讯
```

**输出**：`wiki/companies/000063-中兴通讯/tracking/000063-中兴通讯-跟踪报告-2025-05-16.html`

## 一键运行

```bash
cd /home/maoyd/wiki/tracking/scripts
python run_all.py --stock 000063 --company 中兴通讯
```

参数：
- `--skip-sentiment`：跳过舆情监控（使用模拟数据时）

### HTML报告单独生成

```bash
python module6_html_reporter.py --stock 000063 --company 中兴通讯
```

或重新生成已有跟踪数据的HTML报告：

```bash
python html_generator.py --stock 000063 --company 中兴通讯
```

### 规则验证

```bash
# 验证单家公司
python finsight_tracking_rules.py validate --stock 000063 --company 中兴通讯

# 验证所有公司
python finsight_tracking_rules.py validate

# 列出所有跟踪公司
python finsight_tracking_rules.py list

# 获取路径信息
python finsight_tracking_rules.py path --stock 000063 --company 中兴通讯 --type report
```

## 工作规则

### 规则列表（程序强制执行）

| 规则编号 | 规则名称 | 说明 | 校验方式 |
|----------|----------|------|----------|
| 规则1 | 工作目录规则 | 每个公司的跟踪数据存放在 `companies/<stock>-<name>/tracking/` | `ensure_tracking_dir()` |
| 规则2 | 脚本位置规则 | 五大模块脚本保留在 `tracking/scripts/`（固定位置） | `get_script_dir()` |
| 规则3 | 报告命名规则 | `<stock>-<name>-跟踪报告-<date>.html` | `generate_report_name()` |
| 规则4 | 单报告原则 | 不生成单独HTML，只生成合并报告 | `enforce_single_report_policy()` |
| 规则5 | 前置检查规则 | 只跟踪 finsight_analysis 已完成分析的公司 | `preflight_check()` |
| 规则6 | 目录结构规则 | tracking/ 下必须包含 sentiment/metrics/alerts/updates/ | `ensure_tracking_structure()` |
| 规则7 | HTML报告规则 | 必须通过模块6生成合并HTML报告，禁止手工创建HTML | `validate_html_report_exists()` |
| 规则8 | HTML样式规则 | 统一暗色主题CSS，包含统计卡片、可折叠区块、响应式布局 | `validate_html_content()` |
| 规则9 | HTML内容规则 | 必须包含跟踪事项、指标追踪、舆情监控、预警状态、更新记录五大板块 | `validate_html_content()` |

### 触发条件

| 场景 | 触发模块 | 说明 |
|------|----------|------|
| 上游 finsight_analysis 完成分析报告 | 模块1 | 自动提取跟踪事项 |
| 上游 finsight_factchecker 完成校验 | 模块1 + 模块4 | 提取异常并触发预警 |
| 每日定时（建议 08:00） | 模块2 + 模块3 + 模块4 | 舆情监控 + 指标追踪 + 预警检查 |
| 预警触发（WARNING/CRITICAL） | 模块5 | 自动更新报告并通知 |
| 用户主动查询 | 按需运行 | 识别意图后调用对应模块 |

### 输入处理流程

```
用户查询 / 上游输出
    ↓
解析股票代码 + 公司名（正则匹配 \d{6}）
    ↓
定位 wiki/companies/<stock>-<company>/
    ↓
检查 analysis/*.md 和 metrics/key_metrics.json
    ↓
按触发条件分发到对应模块
```

### 输出规范

- **编码**：UTF-8
- **格式**：Markdown + YAML/JSON 数据附录
- **文件名**：`<date>-<type>.md`
- **预警编号**：`<date>-<level>-<seq>.md`
- **路径**：`wiki/companies/<stock>-<company>/tracking/`

### 异常处理

| 异常类型 | 处理方式 |
|----------|----------|
| 数据缺失 | 跳过该模块，记录日志，继续执行 |
| 解析失败 | 输出错误信息，不中断流程 |
| 目录不存在 | 自动创建 |
| 上游报告不存在 | 提示用户先运行 finsight_analysis |
| 指标数据不存在 | 仅运行基于文本的模块 |

### 模块依赖

```
模块1（提取） → 模块4（预警） → 模块5（更新）
                    ↑
模块2（舆情） ──────┤
                    ↑
模块3（指标） ──────┘
```

- 模块4 依赖模块1、2、3的输出
- 模块5 依赖模块4的预警结果
- 模块2和3可独立并行运行

## 扩展指南

### 接入真实舆情数据源

编辑 `module2_sentiment_monitor.py` 中的 `fetch_real_sentiment()` 函数：

```python
def fetch_real_sentiment(stock_code: str, date: str) -> List[Dict]:
    # 巨潮资讯 API
    cninfo_data = fetch_cninfo(stock_code, date)
    # 东方财富研报
    eastmoney_data = fetch_eastmoney(stock_code, date)
    # 财联社新闻
    cls_data = fetch_cls(stock_code, date)
    # 雪球讨论
    xueqiu_data = fetch_xueqiu(stock_code, date)
    return merge_and_deduplicate([cninfo_data, eastmoney_data, cls_data, xueqiu_data])
```

### 添加自定义预警规则

编辑 `module4_alert_trigger.py` 中的 `ALERT_RULES` 列表：

```python
{
    "id": "RULE-011",
    "name": "自定义规则",
    "category": "异常指标",
    "condition": "custom_metric > threshold",
    "level": "WARNING",
    "message": "触发条件描述",
}
```

然后在 `evaluate_rules()` 中添加评估逻辑。

### 添加新指标

编辑 `module3_metrics_tracker.py` 中的 `CORE_METRICS` 字典：

```python
CORE_METRICS = {
    "new_metric": {
        "name": "新指标名称",
        "unit": "%",
        "direction": "up",  # up=越大越好, down=越小越好
    },
}
```

## 依赖

```bash
pip install pyyaml
```

标准库：json, os, sys, datetime, pathlib, re, shutil, typing

## 版本历史

- v1.0.0 (2025-05-16)：初始版本，五大模块完整实现
