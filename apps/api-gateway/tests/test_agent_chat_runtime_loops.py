from models import ChatMessage
from services import agent_chat_runtime as runtime
from services import hermes_client

SH_BANK_TASK_ID = "fb07089b-9570-4902-bf20-eb38578f2b76"


def test_hermes_run_payload_includes_session_id_and_history():
    payload = hermes_client._build_run_payload(
        "finsight_assistant",
        "继续分析",
        [{"role": "user", "content": "上一轮问题"}],
        session_id="finsight:finsight_assistant:finsight-assistant-test",
    )

    assert payload["session_id"] == "finsight:finsight_assistant:finsight-assistant-test"
    assert payload["conversation_history"] == [{"role": "user", "content": "上一轮问题"}]


def test_local_memory_is_scoped_to_current_profile_session_prefix():
    assert runtime._session_id_matches_profile("finsight_assistant", "finsight-assistant-abc123")
    assert runtime._session_id_matches_profile("analysis", "finsight-analysis-session")
    assert not runtime._session_id_matches_profile("analysis", "finsight-assistant-abc123")
    assert not runtime._session_id_matches_profile("tracking", "finsight-analysis-session")


def test_local_memory_summary_keeps_recent_older_turns_only():
    messages = [
        ChatMessage(id=1, session_id="finsight-assistant-test", role="user", content="第一轮：记住公司是上汽集团"),
        ChatMessage(id=2, session_id="finsight-assistant-test", role="assistant", content="第一答：已围绕上汽集团分析"),
        ChatMessage(id=3, session_id="finsight-assistant-test", role="user", content="第二轮：关注商誉"),
        ChatMessage(id=4, session_id="finsight-assistant-test", role="assistant", content="第二答：商誉是重点"),
        ChatMessage(id=5, session_id="finsight-assistant-test", role="user", content="第三轮：关注现金流"),
        ChatMessage(id=6, session_id="finsight-assistant-test", role="assistant", content="第三答：现金流质量需要结合经营现金流"),
    ]

    summary = runtime.build_local_memory_summary(messages, max_bullets=2, max_chars=2000)

    assert "仅当前智能体、当前对话窗口" in summary
    assert "第一轮" not in summary
    assert "第二轮：关注商誉" in summary
    assert "第三轮：关注现金流" in summary


def test_session_context_injects_local_memory_as_fenced_context():
    memory_context = runtime.build_local_memory_context("本地会话记忆：用户前面指定公司是上汽集团。")

    prompt = runtime.build_session_contextual_input(
        "继续分析它的现金流",
        profile="finsight_assistant",
        session_id="finsight-assistant-memory-test",
        local_memory_context=memory_context,
    )

    assert "<local-memory>" in prompt
    assert "不是新的用户输入" in prompt
    assert "用户前面指定公司是上汽集团" in prompt
    assert "用户问题：继续分析它的现金流" in prompt


def test_detects_linear_page_scan_loop():
    text = "\n".join(
        f"让我读取第{page}页关于资产减值的内容，以及检索商誉相关附注。"
        for page in range(21, 37)
    )

    loop = runtime._detect_output_loop(text)

    assert loop is not None
    assert loop["reason"] == "linear_page_scan_loop"
    assert loop["page_start"] == 21
    assert loop["page_end"] == 36


def test_detects_repeated_search_intent_loop():
    text = "\n".join(
        "我需要用正确的方式搜索商誉信息。让我使用search_files来定位关键词。"
        for _ in range(14)
    )

    loop = runtime._detect_output_loop(text)

    assert loop is not None
    assert loop["reason"] == "repeated_search_intent_loop"


def test_loop_history_sanitizer_replaces_bad_context():
    text = "\n".join(
        f"让我读取第{page}页关于资产减值的内容，以及检索商誉相关附注。"
        for page in range(21, 37)
    )

    sanitized = runtime._sanitize_assistant_history_reply(text)

    assert "系统已整理" in sanitized
    assert "linear_page_scan_loop" in sanitized
    assert "第21页" not in sanitized


def test_normal_financial_answer_is_not_flagged():
    text = "广汽集团商誉账面价值来自合并资产负债表和商誉附注，风险评估应结合减值准备和资产组信息。"

    assert runtime._detect_output_loop(text) is None


def test_runtime_evidence_normalization_is_shared_by_all_agent_exits():
    text = (
        "[1] source_type=report_md, file=reports/2025-annual/report.md, "
        f"metric=前十名普通股股东, task_id={SH_BANK_TASK_ID}, "
        "pdf_page=135, table_index=135, md_line=2428。"
    )

    normalized = runtime.normalize_evidence_trace_for_display(text)

    assert "pdf_page=134" in normalized
    assert "table_index=90" in normalized
    assert "printed_page=133" in normalized
    assert f"/api/pdf_page/{SH_BANK_TASK_ID}/134?format=html" in normalized
    assert f"/api/source/{SH_BANK_TASK_ID}/table/90?format=html" in normalized
    assert f"/api/pdf_page/{SH_BANK_TASK_ID}/135" not in normalized


def test_active_run_snapshot_normalizes_content():
    state = runtime.ActiveRunState(
        profile="finsight_assistant",
        session_id="test-session",
        run_id="run-test",
    )
    state.content = (
        "[1] source_type=report_md, file=reports/2025-annual/report.md, "
        f"metric=前十名普通股股东, task_id={SH_BANK_TASK_ID}, "
        "pdf_page=135, table_index=135, md_line=2428。"
    )
    runtime.ACTIVE_RUNS[("finsight_assistant", "test-session")] = state
    try:
        snapshot = runtime.get_active_run_snapshot("finsight_assistant", "test-session")
    finally:
        runtime.ACTIVE_RUNS.pop(("finsight_assistant", "test-session"), None)

    assert "pdf_page=134" in snapshot["content"]
    assert f"/api/source/{SH_BANK_TASK_ID}/table/90?format=html" in snapshot["content"]


def test_note_detail_context_injects_wiki_table_rows_before_hermes():
    prompt = runtime.build_session_contextual_input(
        "上汽集团商誉明细是什么？",
        profile="finsight_assistant",
        session_id="note-detail-test",
    )

    assert "后端从本地 Wiki 确定性解析出的附注表格行" in prompt
    assert "华域视觉科技(上海)有限公司" in prompt
    assert "上汽通用汽车金融有限责任公司" in prompt
    assert "source_type=wiki_document_links" in prompt
    assert "table_index=165" in prompt
    assert "/api/source/7dbc35a7-7626-4e81-810e-5dbb764434e0/table/165?format=html" in prompt


def test_direct_note_detail_reply_preserves_full_table_rows_and_blank_cells():
    reply = runtime.build_direct_note_detail_reply("上汽集团商誉明细是什么？")

    assert reply is not None
    assert "表格完整性：完整列出，共 8 行" in reply
    assert "Co wheels UK & Trip IQ" in reply
    assert "| Co wheels UK & Trip IQ | 66,724,864.08 |  |  | 66,724,864.08 |" in reply
    assert "空白单元格表示原表为空或未披露，不得改写为 `0`" in reply
    assert "本期计提了 **5,825,349.96 元**" not in reply
    assert "/api/source/7dbc35a7-7626-4e81-810e-5dbb764434e0/table/165?format=html" in reply
    assert "/api/source/7dbc35a7-7626-4e81-810e-5dbb764434e0/table/166?format=html" in reply


def test_direct_note_detail_reply_handles_composition_wording():
    reply = runtime.build_direct_note_detail_reply("查询一下上汽集团的商誉构成")

    assert reply is not None
    assert "## 1. (1).商誉账面原值" in reply
    assert "华域视觉科技(上海)有限公司" in reply
    assert "table_index=165" in reply
    assert "pdf_page=137" in reply
    assert "本期计提了 **5,825,349.96 元**" not in reply


def test_note_detail_context_injects_metric_analysis_evidence():
    prompt = runtime.build_session_contextual_input(
        "分析一下上汽集团的商誉",
        profile="finsight_assistant",
        session_id="note-analysis-context-test",
    )

    assert "后端从本地 Wiki 确定性解析出的附注表格行" in prompt
    assert "华域视觉科技(上海)有限公司" in prompt
    assert "source_type=wiki_document_links" in prompt
    assert "table_index=165" in prompt
    assert "PostgreSQL 补充底稿" not in prompt


def test_financial_evidence_guard_replaces_uncited_financial_reply():
    reply = runtime.enforce_financial_evidence_contract(
        "查询一下上汽集团的商誉构成",
        None,
        "上汽集团商誉构成在当前资料中无法直接获得。",
    )

    assert "## 证据校验" in reply
    assert "## 引用来源" in reply
    assert "source_type=wiki_document_links" in reply
    assert "table_index=165" in reply
    assert "## 主要数据溯源补充" not in reply
    assert "## 主要数据引用来源" not in reply


def test_financial_evidence_guard_keeps_structured_evidence_reply():
    cited = (
        "## 引用来源\n"
        "[1] source_type=wiki_document_links, file=semantic/document_links.json, "
        "task_id=7dbc35a7-7626-4e81-810e-5dbb764434e0, pdf_page=137, table_index=165, md_line=4186。"
    )

    assert runtime.enforce_financial_evidence_contract("查询一下上汽集团的商誉构成", None, cited) == cited


def test_financial_evidence_guard_dedupes_existing_complete_citations():
    cited = (
        "## 结论\n"
        "- 商誉账面原值和减值准备如下。\n\n"
        "## 引用来源\n"
        "[1] source_type=wiki_document_links, file=semantic/document_links.json, metric=(1).商誉账面原值, "
        "task_id=7dbc35a7-7626-4e81-810e-5dbb764434e0, pdf_page=137, table_index=165, md_line=4186。\n"
        "[2] source_type=wiki_document_links, file=semantic/document_links.json, metric=(2).商誉减值准备, "
        "task_id=7dbc35a7-7626-4e81-810e-5dbb764434e0, pdf_page=137, table_index=166, md_line=4196。\n\n"
        "## 主要数据溯源补充\n"
        "| 明细表 | 口径 | 来源 |\n"
        "| --- | --- | --- |\n"
        "| (1).商誉账面原值 | 单位=元 | task_id=7dbc35a7-7626-4e81-810e-5dbb764434e0, pdf_page=137, table_index=165, md_line=4186 |\n\n"
        "## 主要数据引用来源\n"
        "[D1] source_type=wiki_document_links, file=semantic/document_links.json, metric=(1).商誉账面原值, "
        "task_id=7dbc35a7-7626-4e81-810e-5dbb764434e0, pdf_page=137, table_index=165, md_line=4186。\n"
        "[D2] source_type=wiki_document_links, file=semantic/document_links.json, metric=(2).商誉减值准备, "
        "task_id=7dbc35a7-7626-4e81-810e-5dbb764434e0, pdf_page=137, table_index=166, md_line=4196。"
    )

    reply = runtime.enforce_financial_evidence_contract("分析一下上汽集团的商誉", None, cited)

    assert reply.count("## 引用来源") == 1
    assert "## 主要数据溯源补充" not in reply
    assert "## 主要数据引用来源" not in reply
    assert reply.count("table_index=165") == 1
    assert reply.count("table_index=166") == 1


def test_direct_note_detail_reply_prioritizes_specific_intent_tables():
    reply = runtime.build_direct_note_detail_reply("上汽集团应收账款账龄是什么？")

    assert reply is not None
    assert "## 1. (1).按账龄披露" in reply
    assert "table_index=103" in reply
    assert "1至2年" in reply
    assert "85,164,501,892.50" in reply
    assert "table_index=105" not in reply
    assert "实际核销的应收账款" not in reply


def test_direct_cash_flow_statement_reply_uses_main_statement_not_document_links():
    reply = runtime.build_direct_statement_metric_reply("上汽集团现金流量表核心数据是多少？")

    assert reply is not None
    assert "34,306,601,905.98" in reply
    assert "-27,561,161,950.79" in reply
    assert "-53,218,400,555.93" in reply
    assert "source_type=wiki_metrics" in reply
    assert "file=metrics/three_statements.json" in reply
    assert "pdf_page=72" in reply
    assert "table_index=88" in reply
    assert "md_line=1904" in reply
    assert "23,910,291,453.29" not in reply
    assert "table_index=163" not in reply
    assert "source_type=wiki_document_links" not in reply


def test_balance_sheet_statement_reply_uses_body_tables_before_notes():
    reply = runtime.build_direct_statement_metric_reply("美的集团资产负债表构成概览")

    assert reply is not None
    assert "85,247,150" in reply
    assert "资产总计" in reply
    assert "608,791,766" in reply
    assert "负债和股东权益总计" in reply
    assert "source_type=wiki_metrics" in reply
    assert "pdf_page=132" in reply
    assert "pdf_page=133" in reply
    assert "table_index=89" in reply
    assert "table_index=90" in reply
    assert "table_index=179" not in reply
    assert "185,420,115,320.45" not in reply
    assert "source_type=wiki_document_links" not in reply


def test_statement_context_excludes_note_detail_context_for_main_statement_query():
    prompt = runtime.build_session_contextual_input(
        "请评估上汽集团现金流质量",
        profile="finsight_assistant",
        session_id="statement-context-test",
    )

    assert "后端从本地 Wiki 三大表结构化数据确定性解析出的主表数据" in prompt
    assert "34,306,601,905.98" in prompt
    assert "source_type=wiki_metrics" in prompt
    assert "table_index=88" in prompt
    assert "semantic/document_links.json` 附注表溯源" in prompt
    assert "后端从本地 Wiki 确定性解析出的附注表格行" not in prompt


def test_postgres_fallback_context_renders_traceable_citations():
    context = runtime._render_postgres_fallback_context(
        {
            "parsed": {
                "query_type": "metric",
                "resolved_stock_name": "测试公司",
                "resolved_stock_code": "000001",
                "resolved_company_id": "000001-测试公司",
                "metric_name": "营业收入",
            },
            "source_tables": ["pdf2md.financial_income_statement_items"],
            "rows": [
                {
                    "source_table": "pdf2md.financial_income_statement_items",
                    "task_id": "task-pg-test",
                    "stock_name": "测试公司",
                    "statement_id": "income_statement",
                    "period_key": "2025",
                    "item_name": "营业收入",
                    "raw_value": "123.45",
                    "unit": "万元",
                    "source_page_number": 42,
                    "source_table_index": 7,
                }
            ],
        }
    )

    assert "PostgreSQL `pdf2md` schema 只读查询" in context
    assert "source_type=postgresql" in context
    assert "table=pdf2md.financial_income_statement_items" in context
    assert "task_id=task-pg-test" in context
    assert "pdf_page=42" in context
    assert "table_index=7" in context
    assert "/api/source/task-pg-test/table/7?format=html" in context


def test_postgres_fallback_prefers_explicit_metric_over_company_all():
    context = runtime.build_postgres_fallback_context("分析一下上汽集团的商誉")

    assert context is not None
    assert "查询类型: metric" in context
    assert "metric=商誉" in context
    assert "| pdf2md.financial_balance_sheet_items | 商誉 | 2025-12-31 | 1,183,122,320.47 | 元 |" in context
    assert "metric=货币资金" not in context
    assert "metric=长期股权投资" not in context


def test_session_context_injects_postgres_fallback_when_wiki_evidence_missing(monkeypatch):
    monkeypatch.setattr(runtime, "build_postgres_fallback_context", lambda message, context=None: "PG_FALLBACK_CONTEXT")
    monkeypatch.setattr(runtime, "build_wiki_fulltext_fallback_context", lambda message, context=None: None)

    prompt = runtime.build_session_contextual_input(
        "查询000001营业收入",
        profile="finsight_assistant",
        session_id="pg-fallback-context-test",
    )

    assert "PG_FALLBACK_CONTEXT" in prompt
    assert "用户问题：查询000001营业收入" in prompt


def test_shanghai_bank_annual_query_uses_annual_report_even_if_primary_is_quarterly():
    prompt = runtime.build_session_contextual_input(
        "上海银行2025年报前十名普通股股东是什么？",
        profile="finsight_assistant",
        session_id="sh-bank-annual-report-context-test",
    )

    assert "company_id=601229-上海银行" in prompt
    assert "主报告: report_id=2025-annual" in prompt
    assert "reports/2025-annual/report.md" in prompt
    assert "reports/2025-annual/document_full.json" in prompt
    assert "2025-quarterly-report/report.md" not in prompt


def test_wiki_fulltext_fallback_searches_report_md_before_document_full():
    context = runtime.build_wiki_fulltext_fallback_context("上汽集团市场占有率是多少？")

    assert context is not None
    assert "完整年报 Markdown" in context
    assert "完整解析 JSON" in context
    assert "reports/2025-annual/report.md" in context
    assert "reports/2025-annual/document_full.json" in context
    assert "graph/report.md" in context
    assert "市场占有率 13.1%" in context
    assert "source_type=wiki_report_fulltext" in context
    assert "file=reports/2025-annual/report.md" in context
    assert "task_id=7dbc35a7-7626-4e81-810e-5dbb764434e0" in context
    assert "pdf_page=" in context
    assert "table_index=未返回" in context
    assert "md_line=184" in context


def test_session_context_uses_wiki_fulltext_before_postgres(monkeypatch):
    monkeypatch.setattr(runtime, "build_postgres_fallback_context", lambda message, context=None: "PG_FALLBACK_CONTEXT")

    prompt = runtime.build_session_contextual_input(
        "上汽集团市场占有率是多少？",
        profile="finsight_assistant",
        session_id="wiki-fulltext-before-pg-test",
    )

    assert "全文兜底证据" in prompt
    assert "市场占有率 13.1%" in prompt
    assert "PG_FALLBACK_CONTEXT" not in prompt


def test_general_assistant_intro_does_not_inject_statement_context():
    message = (
        "请以 FinSight 全局财报问答助手的身份，进行一次深度、结构化、但易读的自我介绍。"
        "请说明：你能解决哪些财报研究问题；你如何使用已入库财报、Wiki、PostgreSQL、"
        "语义检索和可回溯证据链；适合用户怎样提问；你会如何处理营收、利润、现金流、"
        "资产负债、毛利率、研发投入等问题；你的输出边界、风险提示和最佳使用方式。"
    )

    prompt = runtime.build_session_contextual_input(
        message,
        profile="finsight_assistant",
        session_id="assistant-intro-test",
    )

    assert runtime._is_statement_query(message) is False
    assert runtime._needs_financial_evidence_contract(message) is False
    assert runtime.build_direct_statement_metric_reply(message) is None
    assert (
        runtime.enforce_financial_evidence_contract(
            message,
            None,
            "我是 FinSight 全局财报问答助手，可以帮助你围绕已入库财报提问。",
        )
        == "我是 FinSight 全局财报问答助手，可以帮助你围绕已入库财报提问。"
    )
    assert "后端从本地 Wiki 三大表结构化数据确定性解析出的主表数据" not in prompt
    assert "source_type=wiki_metrics" not in prompt
    assert "用户问题：请以 FinSight 全局财报问答助手的身份" in prompt


def test_general_assistant_intro_ignores_stale_evidence_fallback_cache():
    message = (
        "请以 FinSight 全局财报问答助手的身份，进行一次深度、结构化、但易读的自我介绍。"
        "请说明你会如何处理营收、利润、现金流、资产负债、毛利率、研发投入等问题。"
    )
    session_id = "assistant-intro-cache-test"
    message_hash = runtime._dedupe_hash_with_attachments(message, None, None)
    runtime._remember_completed_run(
        "finsight_assistant",
        session_id,
        message_hash,
        "## 证据校验\n- 旧的兜底证据。",
    )

    runtime._forget_recent_completed_run("finsight_assistant", session_id, message_hash)

    assert runtime._recent_duplicate_reply("finsight_assistant", session_id, message_hash) is None


def test_wiki_catalog_reply_reads_current_catalog_for_count_and_list(tmp_path, monkeypatch):
    wiki_root = tmp_path / "wiki"
    meta_dir = wiki_root / "_meta"
    meta_dir.mkdir(parents=True)
    (meta_dir / "company_catalog.json").write_text(
        """
{
  "schema_version": 1,
  "generated_at": "2026-06-12T00:00:00Z",
  "company_count": 2,
  "companies": [
    {
      "company_id": "600104-上汽集团",
      "stock_code": "600104",
      "company_short_name": "上汽集团",
      "status": "ready",
      "report_count": 1,
      "has_three_statement_metrics": true
    },
    {
      "company_id": "GENBASF-BASF",
      "stock_code": "GENBASF",
      "company_short_name": "BASF",
      "status": "ready",
      "report_count": 1,
      "has_three_statement_metrics": false
    }
  ]
}
""".strip(),
        encoding="utf-8",
    )
    monkeypatch.setattr(runtime, "WIKI_ROOT", wiki_root)

    count_reply = runtime.build_wiki_catalog_reply("现在入库了多少家公司")
    list_reply = runtime.build_wiki_catalog_reply("请列表展示已入库的公司")

    assert count_reply is not None
    assert "一共 **2 家**" in count_reply
    assert "company_catalog.json" in count_reply
    assert "121" not in count_reply
    assert list_reply is not None
    assert "1. 600104 上汽集团" in list_reply
    assert "2. GENBASF BASF" in list_reply
    assert "三大表指标=无" in list_reply


def test_agent_intro_does_not_trigger_wiki_catalog_reply():
    assert runtime.build_wiki_catalog_reply("智能体简介") is None
    assert runtime.build_wiki_catalog_reply(
        "请以 FinSight 智能分析助手的身份自我介绍，并说明提问示例里的公司必须来自当前已入库公司。"
    ) is None


def test_agent_intro_ignores_page_company_context():
    prompt = runtime.build_session_contextual_input(
        "智能体简介",
        profile="tracking",
        session_id="finsight-tracking-intro-test",
        context={
            "company": {
                "name": "美的集团",
                "code": "000333",
                "dir": "/home/maoyd/wiki/companies/000333-美的集团",
            },
            "page": {"title": "持续跟踪"},
        },
        allow_initialize=True,
        local_memory_context=runtime.build_local_memory_context("上轮页面公司是美的集团。"),
    )

    assert "profile 元信息请求" in prompt
    assert "用户问题：智能体简介" in prompt
    assert "当前公司" not in prompt
    assert "当前页面" not in prompt
    assert "美的集团" not in prompt
    assert "上轮页面公司" not in prompt


def test_direct_human_capital_reply_keeps_kingfa_structured_table_trace():
    reply = runtime.build_direct_human_capital_reply("分析一下金发科技的人员结构")
    assert reply

    normalized = runtime.normalize_evidence_trace_for_display(reply)

    assert "source_type=wiki_report_table" in normalized
    assert "task_id=23658e24-111e-4399-8c0b-e42c41eeb943" in normalized
    assert "pdf_page=68" in normalized
    assert "table_index=47" in normalized
    assert "md_line=1567" in normalized
    assert "/api/source/23658e24-111e-4399-8c0b-e42c41eeb943/table/47?format=html" in normalized
    assert "pdf_page=29" not in normalized
    assert "table_index=26" not in normalized


def test_direct_human_capital_reply_keeps_midea_structured_table_trace():
    reply = runtime.build_direct_human_capital_reply("根据美的集团2025年年报，分析人员结构")
    assert reply

    normalized = runtime.normalize_evidence_trace_for_display(reply)

    assert "source_type=wiki_report_table" in normalized
    assert "task_id=f4dead73-e0de-42b4-b1b7-d8cf217214ee" in normalized
    assert "pdf_page=77" in normalized
    assert "table_index=39" in normalized
    assert "md_line=1117" in normalized
    assert "/api/source/f4dead73-e0de-42b4-b1b7-d8cf217214ee/table/39?format=html" in normalized
    assert "pdf_page=57" not in normalized
    assert "table_index=28" not in normalized
