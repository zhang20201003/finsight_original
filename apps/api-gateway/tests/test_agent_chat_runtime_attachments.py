import sys
import threading
import time
from pathlib import Path

import anyio

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services import agent_chat_runtime as runtime


def test_image_attachment_builds_multimodal_runs_input(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "CHAT_UPLOAD_ROOT", tmp_path)
    image_path = tmp_path / "chart.png"
    image_bytes = b"\x89PNG\r\n\x1a\nfake"
    image_path.write_bytes(image_bytes)

    payload = runtime.build_hermes_run_input(
        "这张图里有什么？",
        profile="finsight_assistant",
        session_id="attachment-image-test",
        attachments=[
            {
                "id": "img-1",
                "filename": "chart.png",
                "content_type": "image/png",
                "kind": "image",
                "size": len(image_bytes),
                "path": str(image_path),
            }
        ],
    )

    assert isinstance(payload, list)
    content = payload[0]["content"]
    assert content[0]["type"] == "text"
    assert "用户问题：这张图里有什么？" in content[0]["text"]
    assert content[1]["type"] == "image_url"
    assert content[1]["image_url"]["url"].startswith("data:image/png;base64,")


def test_image_attachment_uses_primary_analysis_without_hermes_image_parts(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "CHAT_UPLOAD_ROOT", tmp_path)
    image_path = tmp_path / "chart.png"
    image_path.write_bytes(b"\x89PNG\r\n\x1a\nfake")

    payload = runtime.build_hermes_run_input(
        "这张图里有什么？",
        profile="finsight_assistant",
        session_id="attachment-image-analysis-test",
        attachments=[
            {
                "id": "img-1",
                "filename": "chart.png",
                "content_type": "image/png",
                "kind": "image",
                "size": image_path.stat().st_size,
                "path": str(image_path),
            }
        ],
        image_analysis_context="图片已优先由本机多模态模型处理。\n\n### 图片 1\n图中包含收入趋势。",
        use_hermes_image_fallback=False,
    )

    assert isinstance(payload, str)
    assert "图片已优先由本机多模态模型处理" in payload
    assert "图中包含收入趋势" in payload
    assert "[Image attached at:" in payload
    assert "image_url" not in payload


def test_pdf_attachment_context_uses_independent_mineru_parse_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "CHAT_UPLOAD_ROOT", tmp_path)
    monkeypatch.setattr(runtime, "CHAT_PDF_PARSE_ROOT", tmp_path / "pdf_parses")
    pdf_path = tmp_path / "report.pdf"
    pdf_path.write_bytes(b"%PDF-1.4\nfake")
    parse_dir = tmp_path / "pdf_parses" / "att-1"
    parse_dir.mkdir(parents=True)
    markdown_path = parse_dir / "result.md"
    markdown_path.write_text("MinerU markdown from chat attachment", encoding="utf-8")
    content_list_path = parse_dir / "content_list.json"
    content_list_path.write_text("[]", encoding="utf-8")
    (parse_dir / "metadata.json").write_text(
        """
{
  "mineru_task_id": "mineru-chat-1",
  "mineru_parse_status": "completed",
  "parse_dir": "%s",
  "markdown_path": "%s",
  "content_list_path": "%s"
}
""".strip()
        % (parse_dir, markdown_path, content_list_path),
        encoding="utf-8",
    )

    context = runtime._document_attachment_context(
        [
            {
                "id": "doc-1",
                "filename": "report.pdf",
                "content_type": "application/pdf",
                "kind": "document",
                "size": pdf_path.stat().st_size,
                "path": str(pdf_path),
                "metadata": {"parse_dir": str(parse_dir), "mineru_task_id": "mineru-chat-1"},
            }
        ]
    )

    assert "MinerU 直连解析任务: mineru-chat-1" in context
    assert "没有进入财报解析前端队列" in context
    assert str(parse_dir) in context
    assert str(markdown_path) in context
    assert "MinerU markdown from chat attachment" in context


def test_pdf_attachment_context_preserves_no_frontend_queue_policy(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "CHAT_UPLOAD_ROOT", tmp_path)
    monkeypatch.setattr(runtime, "CHAT_PDF_PARSE_ROOT", tmp_path / "pdf_parses")
    pdf_path = tmp_path / "report.pdf"
    pdf_path.write_bytes(b"%PDF-1.4\nfake")
    parse_dir = tmp_path / "pdf_parses" / "att-queue"
    parse_dir.mkdir(parents=True)
    (parse_dir / "metadata.json").write_text(
        """
{
  "mineru_submit_status": "submitted",
  "mineru_parse_status": "pending",
  "queue_policy": "direct_mineru_no_pdf2md_frontend_queue",
  "submitted_to_project_queue": false,
  "parse_dir": "%s"
}
""".strip()
        % parse_dir,
        encoding="utf-8",
    )

    context = runtime._document_attachment_context(
        [
            {
                "id": "doc-queue",
                "filename": "report.pdf",
                "content_type": "application/pdf",
                "kind": "document",
                "size": pdf_path.stat().st_size,
                "path": str(pdf_path),
                "metadata": {"parse_dir": str(parse_dir)},
            }
        ]
    )

    assert "独立解析目录" in context
    assert "MinerU 提交状态: submitted" in context
    assert "财报解析前端队列" in context
    assert "不会写入任何公司 Wiki/入库解析产物目录" in context


def test_wait_for_pdf_attachment_parse_refreshes_completed_metadata(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "CHAT_UPLOAD_ROOT", tmp_path)
    monkeypatch.setattr(runtime, "CHAT_PDF_PARSE_ROOT", tmp_path / "pdf_parses")
    pdf_path = tmp_path / "report.pdf"
    pdf_path.write_bytes(b"%PDF-1.4\nfake")
    parse_dir = tmp_path / "pdf_parses" / "att-wait"
    parse_dir.mkdir(parents=True)
    metadata_path = parse_dir / "metadata.json"
    metadata_path.write_text(
        """
{
  "mineru_submit_status": "submitted",
  "mineru_parse_status": "pending",
  "parse_dir": "%s"
}
""".strip()
        % parse_dir,
        encoding="utf-8",
    )

    markdown_path = parse_dir / "result.md"
    content_list_path = parse_dir / "content_list.json"

    def complete_parse():
        time.sleep(0.05)
        markdown_path.write_text("MinerU completed markdown after wait", encoding="utf-8")
        content_list_path.write_text("[]", encoding="utf-8")
        metadata_path.write_text(
            """
{
  "mineru_task_id": "mineru-wait-1",
  "mineru_submit_status": "submitted",
  "mineru_parse_status": "completed",
  "parse_dir": "%s",
  "markdown_path": "%s",
  "content_list_path": "%s"
}
""".strip()
            % (parse_dir, markdown_path, content_list_path),
            encoding="utf-8",
        )

    thread = threading.Thread(target=complete_parse)
    thread.start()
    try:
        async def run_wait_for_parse():
            return await runtime.wait_for_pdf_attachment_parses(
                [
                    {
                        "id": "doc-wait",
                        "filename": "report.pdf",
                        "content_type": "application/pdf",
                        "kind": "document",
                        "size": pdf_path.stat().st_size,
                        "path": str(pdf_path),
                        "metadata": {"parse_dir": str(parse_dir)},
                    }
                ],
                timeout_seconds=2,
                poll_seconds=1,
            )

        statuses = anyio.run(run_wait_for_parse)
    finally:
        thread.join(timeout=1)

    assert statuses[0]["mineru_parse_status"] == "completed"

    context = runtime._document_attachment_context(
        [
            {
                "id": "doc-wait",
                "filename": "report.pdf",
                "content_type": "application/pdf",
                "kind": "document",
                "size": pdf_path.stat().st_size,
                "path": str(pdf_path),
                "metadata": {"parse_dir": str(parse_dir)},
            }
        ]
    )

    assert "MinerU completed markdown after wait" in context
    assert str(markdown_path) in context
