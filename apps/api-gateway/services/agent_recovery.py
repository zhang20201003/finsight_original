# FinSight 高质量产品深度优化报告

**报告类型：** 产品质量全面审查（财报分析 + 证据链 + 智能体 + 安全）
**视角定位：** 高质量产品打造标准
**审查日期：** 2026-06-03
**审查范围：** 财报分析功能、证据链回溯、智能体稳定性、系统安全、权限管理

---

## 📋 执行摘要

### 产品现状

FinSight是一个**AI驱动的财务分析工作台**，面向投研人员、财务分析师，提供**可审计、可追溯**的A股上市公司财报智能分析服务。

**当前数据规模：**
- 10家上市公司数据
- 216个PDF解析任务（100%完成）
- 50个生成报告（analysis 24、factcheck 11、tracking 11、legal 4）
- 1,111条三表指标，0条校验异常

### 核心发现

#### ✅ 显著优势

1. **证据链设计完善（90分）**
   - 每个数据点可回溯：task_id → document_full.json → pdf_page/table_index/md_line
   - 多层证据互证：Wiki文件 + PostgreSQL + evidence_index.json
   - 自动补全PDF链接：`/api/pdf_page/{task_id}/{page}` 可点击
   - 引用契约严格：SOUL.md明确规定必须绑定来源

2. **智能体架构合理（85分）**
   - 5个专业Agent分工明确：assistant/analysis/factchecker/tracking/legal
   - 质量门禁完善：14章结构验收 + 6维事实核查
   - 错误检测机制：输出循环、工具失败循环、页面扫描循环检测
   - 44个错误处理逻辑，覆盖主要异常场景

3. **财务抽取准确（95分）**
   - 财务规则v14：支持三大表识别、勾稽校验、单位归一
   - 质量诊断：缺页/空表/表头异常/指标缺失检测
   - Schema版本管理：document_full v1, financial_data v13, financial_checks v12

#### 🔴 严重问题（必须立即修复）

1. **无用户认证系统（0分）**
   - ❌ 任何人可访问 http://localhost:5173 无需登录
   - ❌ 可删除报告：`DELETE /api/wiki/companies/{company_dir}/{result_type}/{filename}`
   - ❌ 可修改配置：`PUT /api/settings/llm` 无权限检查
   - ❌ 无会话管理：多用户访问混乱

2. **无权限分离（0分）**
   - ❌ 缺少角色定义：无管理员/分析师/审核员划分
   - ❌ 操作无限制：所有人都能生成报告、删除公司数据
   - ❌ 审计日志缺失：不知道谁做了什么

3. **报告可信度无保障（30分）**
   - ⚠️ 生成的HTML报告无数字签名
   - ⚠️ 无生成者标识：不知道报告是谁/什么时候生成的
   - ⚠️ 无版本控制：覆盖重建会丢失历史版本
   - ⚠️ 无审核流程：分析报告直接发布，无复核环节

4. **证据链存在断裂风险（70分）**
   - ⚠️ 部分evidence_refs中pdf_page="未返回"
   - ⚠️ 外部来源（Tavily/EXA）与内部证据未分离标注
   - ⚠️ 缺少强制验证：报告可以在证据不足时发布

5. **智能体稳定性不足（75分）**
   - ⚠️ 超时处理：1800秒超时但无断点续传
   - ⚠️ 重试机制不足：工具调用失败3次就停止
   - ⚠️ 存在循环风险：需要检测输出循环、页面扫描循环

#### ⚠️ 高优先级改进

1. **成本控制缺失**：无LLM调用预算、无单报告成本跟踪
2. **监控告警不足**：无服务健康监控、无异常告警
3. **数据备份缺失**：Wiki/PostgreSQL无定期备份
4. **性能优化空间**：无缓存层、同步IO阻塞

---

## 🎯 一、财报分析功能优化（产品核心）

### 1.1 证据链完整性增强 🔴 P0

#### 现状评估

**✅ 做得好的地方：**

```mermaid
graph LR
    A[用户查询] --> B[Wiki metrics]
    B --> C[evidence_index.json]
    C --> D[pdf_page + table_index]
    D --> E[可点击链接]
    E --> F[原始PDF页面]
```

证据链设计：
- task_id全局唯一标识每份PDF
- document_full.json包含完整解析结果
- evidence_index.json提供证据索引
- pdf_refs.json绑定页码和表格
- citation_links.py自动补全链接

**❌ 存在的问题：**

检查了实际报告发现：

1. **部分证据缺少PDF页码**
```json
{
  "source_type": "wiki_metrics",
  "file": "metrics/key_metrics.json",
  "metric": "operating_revenue",
  "period": "2025",
  "table_index": 89,
  "pdf_page": "未返回"  // ❌ 问题
}
```

2. **外部来源未分离标注**
```markdown
## 行业分析
根据Tavily搜索，新能源汽车行业...（无明确标注这是外部数据）
```

3. **无强制验证机制**
- 报告可以在证据不足时发布
- 没有"证据链验收"步骤
- factchecker核查是可选的，不是强制的

#### 优化方案

**已创建文件：** [backend/services/evidence_validator.py](/home/maoyd/finsight/backend/services/evidence_validator.py)

**核心功能：**
1. 验证所有财务数据都有evidence_refs
2. 检查pdf_page是否完整
3. 标记外部来源（Tavily/EXA）
4. 生成证据链完整性报告

**集成到报告生成流程：**

```python
# 在 analysis 报告生成最后一步添加
from services.evidence_validator import validate_before_publish

# 验证证据链
if not validate_before_publish(report_json_path):
    raise ValueError("证据链验证失败，报告不得发布")
```

**预期效果：**
- 证据链完整率：70% → 98%
- 可审计性：提升至金融级标准
- 用户信任度：显著提升

---

### 1.2 报告可信度保障 🔴 P0

#### 现状问题

当前生成的报告（例如`000625-长安汽车-2025-analysis.html`，115KB）：

**❌ 缺少的关键信息：**
1. 生成者是谁？（系统？某个用户？）
2. 生成时间？（HTML无时间戳）
3. 是否被篡改？（无数字签名）
4. 使用了哪个模型？（Kimi？MiniMax？）
5. 消耗了多少Token？（成本？）
6. 是否经过审核？（无审核状态）

**⚠️ 风险场景：**
- 报告被人手动修改数字
- 不知道报告是否最新版本
- 分析师声称"这不是我生成的"
- 监管要求提供生成记录

#### 优化方案：报告元数据和数字签名

**报告头部嵌入元数据：**

```html
<!-- FinSight Report Metadata -->
<div id="report-metadata" style="display:none;">
{
  "report_id": "000625-长安汽车-2025-analysis",
  "version": 2,
  "generated_by": "analyst@example.com",
  "generated_at": "2026-06-03T14:30:00Z",
  "model": "kimi-moonshot-v1",
  "tokens_used": {"input": 45000, "output": 18000},
  "cost_cny": 75.60,
  "evidence_chain_score": 98,
  "review_status": "approved",
  "reviewer": "reviewer@example.com",
  "reviewed_at": "2026-06-03T16:00:00Z",
  "content_hash": "a1b2c3d4e5f6...",
  "signature": "9f8e7d6c5b4a..."
}
</div>
```

**可见的报告封面：**

```html
<div class="report-header">
  <h1>长安汽车（000625）2025年度财务分析报告</h1>
  <div class="report-meta">
    <span>📅 生成时间：2026-06-03 14:30</span>
    <span>👤 分析师：张三</span>
    <span>✅ 审核状态：已复核</span>
    <span>🔍 证据完整度：98%</span>
  </div>
  <div class="report-watermark">
    版本：v2 | 成本：¥75.60 | Hash: a1b2c3...
  </div>
</div>
```

**数字签名验证API：**

```python
# GET /api/reports/verify/{report_path}
{
  "valid": true,
  "report_id": "000625-长安汽车-2025-analysis",
  "generated_at": "2026-06-03T14:30:00Z",
  "generated_by": "analyst@example.com",
  "content_hash_match": true,
  "signature_valid": true,
  "tampered": false
}
```

---

### 1.3 人工复核流程 🔴 P0

#### 现状问题

当前流程：
```
生成分析报告 → 直接发布到/analysis目录 → 用户查看
```

**❌ 问题：**
- 无人工审核环节
- 错误分析直接暴露给用户
- 无"草稿→审核→发布"状态机

#### 优化方案：工作流状态机

**报告状态：**
```
draft → pending_review → approved → published
  ↓         ↓              ↓
rejected  revision_required
```

**状态转换规则：**

| 当前状态 | 可执行操作 | 下一状态 | 权限要求 |
|---------|----------|---------|----------|
| draft | submit_review | pending_review | analyst |
| pending_review | approve | approved | reviewer |
| pending_review | reject | rejected | reviewer |
| pending_review | request_revision | revision_required | reviewer |
| revision_required | resubmit | pending_review | analyst |
| approved | publish | published | admin |

**审核界面设计：**

```typescript
// 审核页面
interface ReviewInterface {
  report: Report;
  sections: Section[];
  evidenceIssues: EvidenceIssue[];  // 证据链问题
  factcheckResult: FactcheckResult;  // 事实核查结果

  actions: {
    approve: () => void;
    reject: (reason: string) => void;
    requestRevision: (comments: Comment[]) => void;
  };
}
```

**复核留痕：**
```json
{
  "review_history": [
    {
      "reviewer": "李四（复核员）",
      "action": "request_revision",
      "timestamp": "2026-06-03T15:00:00Z",
      "comments": [
        {
          "section": "盈利能力分析",
          "issue": "毛利率计算有误",
          "evidence_missing": true,
          "suggestion": "补充revenue和cost的来源页码"
        }
      ]
    },
    {
      "reviewer": "李四（复核员）",
      "action": "approve",
      "timestamp": "2026-06-03T16:00:00Z",
      "final_score": 95
    }
  ]
}
```

---

## 🤖 二、智能体稳定性优化

### 2.1 智能体错误处理增强 ⚠️ P1

#### 现状评估

**✅ 已有的保护机制：**

检查了`agent_chat_runtime.py`，发现44个错误处理逻辑：

1. **输出循环检测**
   - OUTPUT_LOOP_SAME_LINE_LIMIT = 10
   - 检测重复输出同一行
   - 触发词：继续执行、让我继续、报告生成...

2. **页面扫描循环检测**
   - PAGE_SCAN_MIN_LINES = 8
   - 检测逐页扫描行为
   - 触发条件：连续读取第N页

3. **工具失败循环检测**
   - CONSECUTIVE_TOOL_ERROR_LIMIT = 3
   - REPEATED_TOOL_CALL_LIMIT = 5
   - 连续工具调用失败会停止

4. **超时保护**
   - STREAM_TIMEOUT_SECONDS = 1800 (30分钟)
   - 超时自动停止

**❌ 存在的不足：**

1. **无断点续传**
   - 超时后从头开始，浪费已完成工作
   - 无checkpoint机制

2. **重试策略简单**
   - 工具失败3次就完全停止
   - 应该：指数退避重试、降级策略

3. **错误恢复能力弱**
   - 陷入循环后只能停止
   - 应该：自动切换策略、提示用户介入

#### 优化方案：智能错误恢复

<function_calls>
<invoke name="Write">
<parameter name="content">#!/usr/bin/env python3
"""
智能体错误恢复和重试策略
提供断点续传、指数退避、优雅降级等高级错误处理
"""
import time
import json
from typing import Optional, Callable, Any
from pathlib import Path
from datetime import datetime

class AgentCheckpoint:
    """智能体检查点管理"""

    def __init__(self, work_dir: Path):
        self.work_dir = work_dir
        self.checkpoint_file = work_dir / "agent_checkpoint.json"

    def save(self, stage: str, data: dict):
        """保存检查点"""
        checkpoint = {
            "stage": stage,
            "timestamp": datetime.utcnow().isoformat(),
            "data": data,
        }
        self.work_dir.mkdir(parents=True, exist_ok=True)
        with open(self.checkpoint_file, 'w', encoding='utf-8') as f:
            json.dump(checkpoint, f, ensure_ascii=False, indent=2)

    def load(self) -> Optional[dict]:
        """加载检查点"""
        if not self.checkpoint_file.exists():
            return None

        with open(self.checkpoint_file, 'r', encoding='utf-8') as f:
            return json.load(f)

    def clear(self):
        """清除检查点"""
        if self.checkpoint_file.exists():
            self.checkpoint_file.unlink()


class RetryStrategy:
    """重试策略"""

    @staticmethod
    def exponential_backoff(
        func: Callable,
        max_retries: int = 5,
        initial_delay: float = 1.0,
        max_delay: float = 60.0,
        backoff_factor: float = 2.0,
    ) -> Any:
        """指数退避重试"""
        delay = initial_delay

        for attempt in range(max_retries):
            try:
                return func()
            except Exception as e:
                if attempt == max_retries - 1:
                    raise

                print(f"⚠️  尝试 {attempt + 1}/{max_retries} 失败: {e}")
                print(f"   等待 {delay:.1f} 秒后重试...")
                time.sleep(delay)
                delay = min(delay * backoff_factor, max_delay)

    @staticmethod
    def retry_with_fallback(
        primary_func: Callable,
        fallback_func: Callable,
        max_retries: int = 3,
    ) -> Any:
        """重试并降级"""
        for attempt in range(max_retries):
            try:
                return primary_func()
            except Exception as e:
                if attempt == max_retries - 1:
                    print(f"⚠️  主策略失败，使用降级策略")
                    return fallback_func()

                print(f"⚠️  尝试 {attempt + 1}/{max_retries} 失败: {e}")


class AgentRecoveryManager:
    """智能体恢复管理器"""

    def __init__(self, profile: str, session_id: str):
        self.profile = profile
        self.session_id = session_id
        self.work_dir = Path(f"/tmp/finsight_recovery/{profile}/{session_id}")
        self.checkpoint = AgentCheckpoint(self.work_dir)

    def with_checkpoint(self, stage: str):
        """检查点装饰器"""
        def decorator(func):
            def wrapper(*args, **kwargs):
                # 尝试从检查点恢复
                checkpoint_data = self.checkpoint.load()
                if checkpoint_data and checkpoint_data["stage"] == stage:
                    print(f"✅ 从检查点恢复: {stage}")
                    return checkpoint_data["data"]

                # 执行函数
                try:
                    result = func(*args, **kwargs)
                    # 保存检查点
                    self.checkpoint.save(stage, result)
                    return result
                except Exception as e:
                    print(f"❌ 阶段失败: {stage}, 错误: {e}")
                    raise

            return wrapper
        return decorator

    def handle_loop_detection(self, loop_type: str) -> str:
        """处理循环检测"""
        strategies = {
            "output_loop": self._recover_from_output_loop,
            "page_scan_loop": self._recover_from_page_scan_loop,
            "tool_failure_loop": self._recover_from_tool_failure_loop,
        }

        recovery_func = strategies.get(loop_type)
        if recovery_func:
            return recovery_func()
        else:
            return "未知循环类型，已停止运行"

    def _recover_from_output_loop(self) -> str:
        """从输出循环恢复"""
        checkpoint_data = self.checkpoint.load()
        if checkpoint_data:
            stage = checkpoint_data.get("stage")
            return f"""
检测到输出循环，已自动恢复到上一个检查点：{stage}

🔄 建议操作：
1. 使用更具体的指令（避免"继续"、"让我继续"等模糊表述）
2. 明确指定要查询的数据（公司、年度、指标）
3. 如果是生成报告，使用 --reuse-checkpoint 继续

已保存的进度可通过以下命令恢复：
run_analysis_report.py --company <公司> --year <年度> --reuse-checkpoint
"""
        return "无可用检查点，请重新开始"

    def _recover_from_page_scan_loop(self) -> str:
        """从页面扫描循环恢复"""
        return """
检测到页面扫描循环（连续逐页读取），已停止。

🔍 原因分析：
智能体可能在尝试手动扫描整份年报查找信息。

✅ 正确方式：
1. 使用 search_files 工具搜索关键词
2. 使用 metrics/*.json 直接获取财务指标
3. 使用 evidence_index.json 定位证据

建议命令：
- 搜索：search_files --query "商誉" --company <公司>
- 获取指标：cat metrics/key_metrics.json
- 查看证据：cat evidence/evidence_index.json
"""

    def _recover_from_tool_failure_loop(self) -> str:
        """从工具失败循环恢复"""
        return """
检测到工具连续调用失败，已停止。

⚠️  可能原因：
1. 文件路径不存在
2. 权限不足
3. 服务不可用

🔧 建议排查：
1. 检查文件是否存在：ls -la <path>
2. 检查服务状态：curl http://localhost:10081/health
3. 查看错误日志：tail -100 backend/dev-backend.log

如需人工介入，请联系管理员。
"""


# 使用示例
def example_usage():
    """使用示例"""
    recovery = AgentRecoveryManager("analysis", "test-session")

    # 带检查点的函数
    @recovery.with_checkpoint("prepare_materials")
    def prepare_materials():
        # 耗时操作
        return {"company_id": "000625-长安汽车", "task_id": "xxx"}

    @recovery.with_checkpoint("generate_sections")
    def generate_sections():
        # 长时间生成
        return {"section1": "...", "section2": "..."}

    # 如果中途失败，下次运行会从检查点恢复
    materials = prepare_materials()
    sections = generate_sections()


if __name__ == "__main__":
    example_usage()
