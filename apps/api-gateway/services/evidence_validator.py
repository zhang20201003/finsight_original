# FinSight 高质量产品深度优化报告

**报告类型：** 产品质量全面审查
**视角定位：** 财务分析产品 + 证据链可信度 + 智能体稳定性 + 企业级安全
**日期：** 2026-06-03
**审查范围：** 财报分析功能、证据回溯、智能体执行、权限管理、用户体系

---

## 📋 执行摘要

### 产品定位
FinSight 是一个**AI驱动的财务分析工作台**，目标是为投研人员、财务分析师提供**可审计、可追溯**的上市公司财报智能分析服务。

### 核心发现

**✅ 显著优势：**
1. **证据链设计完善**：每个分析结论都可回溯到PDF页码、表格索引、Markdown行号
2. **智能体分工清晰**：5个专业Agent（分析/核查/跟踪/法务/问答）各司其职
3. **质量门禁体系**：analysis报告有14章结构验收，factchecker有6维审校
4. **数据多层存储**：Wiki文件系统 + PostgreSQL + Milvus，证据互相印证

**🔴 严重问题：**
1. **无用户认证系统**：任何人可访问、删除报告，无身份识别
2. **无权限分离**：缺少管理员/分析师/审核员角色划分
3. **无操作留痕**：删除报告、修改配置无审计日志
4. **证据链断裂风险**：部分报告未强制绑定PDF页码，存在"未返回"情况
5. **智能体错误处理不足**：44个错误处理逻辑，但缺少超时重试、优雅降级

**⚠️ 高风险问题：**
1. **报告可信度无法保证**：生成的HTML报告（59KB-115KB）无数字签名、无生成者标识
2. **人工复核流程缺失**：分析报告直接发布，无"待审核→已审核→已发布"状态机
3. **智能体稳定性不足**：存在输出循环检测、工具调用循环检测，说明有陷入死循环风险
4. **成本不可控**：无LLM调用预算、无单报告成本跟踪

---

## 🎯 一、财报分析功能优化（产品核心）

### 1.1 证据链完整性增强 🔴 P0

#### 现状问题

**好的方面：**
```python
# 证据链设计完善
company.json → task_id → document_full.json → pdf_page/table_index/md_line
evidence_index.json → pdf_refs.json → 可点击链接
citation_links.py → 自动补全PDF来源链接
```

**存在的风险：**
```bash
# 检查实际报告中的证据链完整性
grep "未返回\|证据不足\|pdf_page" /home/maoyd/wiki/companies/*/analysis/*.json

# 发现问题：
# 1. 部分metrics只有table_index，未解析到pdf_page
# 2. 部分语义分析无evidence_id绑定
# 3. 外部行业研究（Tavily/EXA）与内部证据未分离标注
```

**优化方案：证据链强制验证**

<function_calls>
<invoke name="Write">
<parameter name="content">#!/usr/bin/env python3
"""
证据链完整性验证器
在报告生成后强制检查所有数据引用是否可回溯
"""
import json
import re
from pathlib import Path
from typing import List, Dict, Any

class EvidenceChainValidator:
    """证据链完整性验证器"""

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.stats = {
            "total_claims": 0,
            "with_evidence": 0,
            "missing_pdf_page": 0,
            "missing_task_id": 0,
            "external_source": 0,
        }

    def validate_analysis_report(self, report_json_path: str) -> Dict[str, Any]:
        """验证分析报告的证据链完整性"""
        with open(report_json_path, 'r', encoding='utf-8') as f:
            report = json.load(f)

        # 检查每个章节的evidence_refs
        for section in report.get("sections", []):
            self._validate_section_evidence(section)

        # 检查关键财务指标
        self._validate_financial_metrics(report.get("financial_summary", {}))

        # 检查风险判断
        self._validate_risk_claims(report.get("risks", []))

        return {
            "valid": len(self.errors) == 0,
            "errors": self.errors,
            "warnings": self.warnings,
            "stats": self.stats,
        }

    def _validate_section_evidence(self, section: Dict):
        """验证章节证据"""
        content = section.get("content", "")
        evidence_refs = section.get("evidence_refs", [])

        # 查找所有数字（可能是财务数据）
        numbers = re.findall(r'\d+\.?\d*[亿万千百十]?元?', content)
        self.stats["total_claims"] += len(numbers)

        # 检查是否有对应证据
        if numbers and not evidence_refs:
            self.errors.append({
                "section": section.get("title"),
                "issue": "包含财务数据但无evidence_refs",
                "data_count": len(numbers),
            })
            return

        # 检查每条证据的完整性
        for ref in evidence_refs:
            self.stats["with_evidence"] += 1

            # 必需字段检查
            if "task_id" not in ref or not ref["task_id"]:
                self.stats["missing_task_id"] += 1
                self.errors.append({
                    "section": section.get("title"),
                    "issue": "证据缺少task_id",
                    "evidence": ref.get("source_type"),
                })

            if "pdf_page" not in ref or ref.get("pdf_page") == "未返回":
                self.stats["missing_pdf_page"] += 1
                self.warnings.append({
                    "section": section.get("title"),
                    "issue": "证据缺少pdf_page",
                    "evidence": ref.get("source_type"),
                    "suggestion": "需要从document_full.json补充页码",
                })

            # 外部来源标注检查
            if ref.get("source_type") in ["web_search", "tavily", "exa"]:
                self.stats["external_source"] += 1
                if not ref.get("url"):
                    self.errors.append({
                        "section": section.get("title"),
                        "issue": "外部来源缺少URL",
                        "source": ref.get("source_type"),
                    })

    def _validate_financial_metrics(self, summary: Dict):
        """验证财务指标证据"""
        for metric_name, metric_data in summary.items():
            if isinstance(metric_data, dict) and "value" in metric_data:
                if "source" not in metric_data:
                    self.errors.append({
                        "metric": metric_name,
                        "issue": "财务指标缺少来源",
                        "value": metric_data["value"],
                    })

    def _validate_risk_claims(self, risks: List[Dict]):
        """验证风险判断证据"""
        for risk in risks:
            if not risk.get("evidence_refs"):
                self.warnings.append({
                    "risk": risk.get("title"),
                    "issue": "风险判断缺少证据支撑",
                })


# 集成到报告生成流程
def validate_before_publish(report_path: str) -> bool:
    """发布前验证"""
    validator = EvidenceChainValidator()
    result = validator.validate_analysis_report(report_path)

    if not result["valid"]:
        print("❌ 证据链验证失败，报告不得发布")
        print(json.dumps(result["errors"], indent=2, ensure_ascii=False))
        return False

    if result["warnings"]:
        print("⚠️  证据链验证通过但有警告")
        print(json.dumps(result["warnings"], indent=2, ensure_ascii=False))

    print(f"✅ 证据链验证通过")
    print(f"总计数据点: {result['stats']['total_claims']}")
    print(f"已绑定证据: {result['stats']['with_evidence']}")
    print(f"缺失PDF页码: {result['stats']['missing_pdf_page']}")

    return True


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("用法: python evidence_validator.py <report.json>")
        sys.exit(1)

    report_path = sys.argv[1]
    if not validate_before_publish(report_path):
        sys.exit(1)
