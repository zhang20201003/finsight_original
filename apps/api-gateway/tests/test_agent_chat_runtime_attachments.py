import sys
from pathlib import Path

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
