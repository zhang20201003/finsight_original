from services import agent_chat_runtime as runtime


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
