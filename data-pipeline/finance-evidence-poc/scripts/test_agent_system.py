#!/usr/bin/env python3
"""
测试主从智能体系统 - 使用已有数据验证写作Agent和核实Agent
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import duckdb

from finance_evidence_poc.agents.base import ExtractedFacts
from finance_evidence_poc.agents.writing_agent import ReportWritingAgent
from finance_evidence_poc.agents.verification_agent import FactVerificationAgent


def load_facts_from_db(db_path: str) -> ExtractedFacts:
    """从已有DuckDB加载facts数据"""
    con = duckdb.connect(db_path)
    
    total = con.execute("SELECT COUNT(*) FROM financial_facts_primary").fetchone()[0]
    normalized = con.execute(
        "SELECT COUNT(metric_name_canonical) FROM financial_facts_primary"
    ).fetchone()[0]
    anomalies = con.execute("SELECT COUNT(*) FROM cross_validation_anomalies").fetchone()[0]
    
    facts = con.execute("""
        SELECT 
            company_name_canonical,
            metric_name_canonical,
            period_label_canonical,
            value_normalized,
            unit_canonical
        FROM financial_facts_primary
        WHERE metric_name_canonical IS NOT NULL
          AND value_normalized IS NOT NULL
        ORDER BY company_name_canonical, metric_name_canonical
        LIMIT 100
    """).fetchdf().to_dict("records")
    
    con.close()
    
    return ExtractedFacts(
        facts=facts,
        db_path=Path(db_path),
        total_facts=total,
        normalized_count=normalized,
        accuracy=round(normalized / total, 4) if total > 0 else 0.0,
        anomaly_count=anomalies
    )


def test_writing_agent(facts: ExtractedFacts):
    """测试财报写作子Agent"""
    print("=" * 60)
    print("测试: 财报写作子Agent")
    print("=" * 60)
    
    agent = ReportWritingAgent()
    result = agent.execute(
        extracted_facts=facts,
        industry_data={"行业平均ROE": "12.5%", "行业平均资产负债率": "85.0%"}
    )
    
    if result.success and result.data:
        report = result.data
        print(f"✅ 报告生成成功")
        print(f"   标题: {report.title}")
        print(f"   章节: {', '.join(report.sections)}")
        print(f"   字数: {len(report.content)}")
        print(f"   引用来源: {report.sources_cited}")
        
        # 保存报告
        output_path = Path("data/reports/test_report.md")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(report.content)
        print(f"   报告已保存: {output_path}")
        
        return report
    else:
        print(f"❌ 报告生成失败: {result.error}")
        return None


def test_verification_agent(report, facts: ExtractedFacts):
    """测试事实核实子Agent"""
    print()
    print("=" * 60)
    print("测试: 事实核实子Agent")
    print("=" * 60)
    
    agent = FactVerificationAgent()
    result = agent.execute(report=report, facts=facts)
    
    if result.success and result.data:
        vr = result.data
        print(f"✅ 核实完成")
        print(f"   通过状态: {'通过' if vr.passed else '未完全通过'}")
        print(f"   置信度: {vr.confidence:.1%}")
        print(f"   发现问题: {len(vr.issues)} 项")
        
        if vr.issues:
            for issue in vr.issues:
                print(f"   - [{issue.get('severity')}] {issue.get('type')}: {issue.get('note')}")
        
        return vr
    else:
        print(f"❌ 核实失败: {result.error}")
        return None


def test_orchestrator_graph():
    """测试LangGraph工作流编译"""
    print()
    print("=" * 60)
    print("测试: LangGraph工作流")
    print("=" * 60)
    
    from finance_evidence_poc.orchestrator import build_orchestrator
    
    try:
        app = build_orchestrator()
        print("✅ 工作流编译成功")
        
        # 打印工作流结构（简化）
        print("   节点: retrieve → extract → industry → write → verify → finalize")
        print("   条件路由:")
        print("     - 检索失败 → 重试（最多3次）")
        print("     - 解析准确率<70% → 终止")
        print("     - 解析准确率70-90% → 告警但继续")
        return True
    except Exception as e:
        print(f"❌ 工作流编译失败: {e}")
        return False


def main():
    db_path = "data/backup_20260428_235827_v3/evidence.duckdb"
    
    if not Path(db_path).exists():
        print(f"❌ 数据库不存在: {db_path}")
        print("请先运行 ingestion 流程生成数据")
        return 1
    
    print("加载facts数据...")
    facts = load_facts_from_db(db_path)
    print(f"   加载完成: {facts.total_facts} facts, 准确率 {facts.accuracy:.1%}")
    
    # 测试1: 写作Agent
    report = test_writing_agent(facts)
    
    # 测试2: 核实Agent
    if report:
        test_verification_agent(report, facts)
    
    # 测试3: 工作流编译
    test_orchestrator_graph()
    
    print()
    print("=" * 60)
    print("测试完成")
    print("=" * 60)
    
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
