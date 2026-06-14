import json
import asyncio
import uuid
import base64
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any, AsyncGenerator

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from sqlmodel import Session, select
from sqlmodel.ext.asyncio.session import AsyncSession
from sse_starlette.sse import EventSourceResponse

from database import get_session, get_async_session
from models import PetState, ChatMessage, InteractionLog
from schemas import (
    ChatAttachment,
    ChatAttachmentUploadRequest,
    ChatAttachmentUploadResponse,
    ChatRequest,
    ChatResponse,
    AchievementResponse,
)
from services.agent_chat_runtime import (
    HISTORY_LIMIT,
    chat_history_response,
    collect_chat_reply,
    get_active_run_snapshot,
    has_active_run,
    save_message,
    stop_active_run,
    stream_active_run_events,
    stream_chat_reply,
)
from services.hermes_model_control import maybe_handle_model_control
from services.achievement_checker import check_achievements
from routers.pet import apply_decay, perform_action

router = APIRouter(tags=["chat"])

HERMES_SESSION_ID = "finsight-assistant-session"
HERMES_SESSION_PREFIX = "finsight-assistant"
CHAT_UPLOAD_DIR = Path(__file__).resolve().parents[1] / "data" / "chat_uploads"
CHAT_PDF_PARSE_DIR = CHAT_UPLOAD_DIR / "pdf_parses"
MINERU_API_BASE = os.environ.get("MINERU_API_URL", "http://127.0.0.1:8003").rstrip("/")
VLM_API_BASE = os.environ.get("VLM_API_URL", "http://127.0.0.1:8002").rstrip("/")
CHAT_PDF_PARSE_SUBMIT_TIMEOUT = float(os.environ.get("CHAT_PDF_PARSE_SUBMIT_TIMEOUT", "60"))
CHAT_PDF_PARSE_STATUS_TIMEOUT = float(os.environ.get("CHAT_PDF_PARSE_STATUS_TIMEOUT", "30"))
CHAT_PDF_PARSE_POLL_INTERVAL = float(os.environ.get("CHAT_PDF_PARSE_POLL_INTERVAL", "5"))
CHAT_PDF_PARSE_MAX_POLLS = int(os.environ.get("CHAT_PDF_PARSE_MAX_POLLS", "360"))
MAX_CHAT_IMAGE_COUNT = 4
MAX_CHAT_ATTACHMENT_COUNT = 6
MAX_CHAT_IMAGE_BYTES = 10 * 1024 * 1024
MAX_CHAT_DOCUMENT_BYTES = 25 * 1024 * 1024
IMAGE_CONTENT_TYPES = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "image/gif": ".gif",
}
DOCUMENT_CONTENT_TYPES = {
    "application/pdf": ".pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/msword": ".doc",
    "text/markdown": ".md",
    "text/x-markdown": ".md",
    "text/plain": ".txt",
    "text/csv": ".csv",
    "application/json": ".json",
    "application/rtf": ".rtf",
    "text/rtf": ".rtf",
}
DOCUMENT_SUFFIX_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".doc": "application/msword",
    ".md": "text/markdown",
    ".markdown": "text/markdown",
    ".txt": "text/plain",
    ".csv": "text/csv",
    ".json": "application/json",
    ".rtf": "application/rtf",
}
DATA_URL_RE = re.compile(r"^data:(?P<mime>[^;,]+)?;base64,(?P<data>.+)$", re.DOTALL)


def _now_iso() -> str:
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _decode_image_payload(payload: Any) -> bytes | None:
    if not isinstance(payload, str):
        return None
    value = payload
    if "," in value and value.lower().startswith("data:"):
        value = value.split(",", 1)[1]
    try:
        return base64.b64decode(value, validate=False)
    except Exception:
        return None


def _save_mineru_images(images: Any, images_dir: Path) -> int:
    if not isinstance(images, dict):
        return 0
    images_dir.mkdir(parents=True, exist_ok=True)
    saved = 0
    for name, payload in images.items():
        image_bytes = _decode_image_payload(payload)
        if not image_bytes:
            continue
        safe_name = Path(str(name or f"image_{saved + 1}.jpg")).name
        if not Path(safe_name).suffix:
            safe_name = f"{safe_name}.jpg"
        (images_dir / safe_name).write_bytes(image_bytes)
        saved += 1
    return saved


def _select_mineru_result_file(payload: dict[str, Any]) -> tuple[str | None, dict[str, Any] | None]:
    results = payload.get("results")
    if not isinstance(results, dict):
        return None, None
    for file_name, file_data in results.items():
        if isinstance(file_data, dict) and file_data.get("md_content") is not None:
            return str(file_name), file_data
    return None, None


def _save_mineru_pdf_result(parse_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    file_name, file_data = _select_mineru_result_file(payload)
    summary: dict[str, Any] = {
        "status": "completed" if file_data else "completed_without_markdown",
        "saved_at": _now_iso(),
        "mineru_backend": payload.get("backend"),
        "mineru_version": payload.get("version"),
        "result_file": file_name,
        "parse_dir": str(parse_dir),
        "artifacts": {},
    }
    _write_json(parse_dir / "result_payload_summary.json", summary)
    if not file_data:
        return summary

    markdown = str(file_data.get("md_content") or "")
    if markdown:
        (parse_dir / "result.md").write_text(markdown, encoding="utf-8")
        summary["artifacts"]["result.md"] = str(parse_dir / "result.md")

    artifact_map = {
        "middle_json": "middle.json",
        "model_output": "model_output.json",
        "content_list": "content_list.json",
    }
    for key, filename in artifact_map.items():
        if key in file_data:
            path = parse_dir / filename
            _write_json(path, file_data[key])
            summary["artifacts"][filename] = str(path)

    image_count = _save_mineru_images(file_data.get("images"), parse_dir / "images")
    if image_count:
        summary["artifacts"]["images"] = str(parse_dir / "images")
        summary["image_count"] = image_count

    _write_json(parse_dir / "result_payload_summary.json", summary)
    return summary


async def _poll_mineru_pdf_result(mineru_task_id: str, parse_dir: Path) -> None:
    metadata_path = parse_dir / "metadata.json"
    metadata: dict[str, Any] = {}
    if metadata_path.exists():
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        except Exception:
            metadata = {}

    async with httpx.AsyncClient(timeout=httpx.Timeout(CHAT_PDF_PARSE_STATUS_TIMEOUT, connect=5.0)) as client:
        for attempt in range(1, CHAT_PDF_PARSE_MAX_POLLS + 1):
            await asyncio.sleep(CHAT_PDF_PARSE_POLL_INTERVAL)
            try:
                status_response = await client.get(f"{MINERU_API_BASE}/tasks/{mineru_task_id}")
                status_payload = status_response.json() if status_response.content else {}
                if not status_response.is_success:
                    metadata.update(
                        {
                            "mineru_parse_status": "status_failed",
                            "mineru_status_http_status": status_response.status_code,
                            "mineru_status_error": status_payload.get("detail") or status_payload.get("error") or status_response.text,
                            "last_polled_at": _now_iso(),
                        }
                    )
                    _write_json(metadata_path, metadata)
                    if status_response.status_code == 404:
                        return
                    continue

                raw_status = status_payload.get("status") or status_payload.get("state") or status_payload.get("task_status")
                status = str(raw_status or "unknown").lower()
                metadata.update(
                    {
                        "mineru_parse_status": status,
                        "mineru_status_payload": status_payload,
                        "last_polled_at": _now_iso(),
                        "poll_attempt": attempt,
                    }
                )
                _write_json(metadata_path, metadata)

                if status in {"failed", "error", "failure", "cancelled"}:
                    metadata["mineru_parse_error"] = (
                        status_payload.get("error") or status_payload.get("message") or status_payload.get("detail") or status
                    )
                    _write_json(metadata_path, metadata)
                    return

                if status != "completed":
                    continue

                result_response = await client.get(f"{MINERU_API_BASE}/tasks/{mineru_task_id}/result")
                result_payload = result_response.json() if result_response.content else {}
                if not result_response.is_success:
                    metadata.update(
                        {
                            "mineru_parse_status": "completed_result_fetch_failed",
                            "mineru_result_http_status": result_response.status_code,
                            "mineru_result_error": result_payload.get("detail") or result_payload.get("error") or result_response.text,
                            "completed_at": _now_iso(),
                        }
                    )
                    _write_json(metadata_path, metadata)
                    return

                summary = _save_mineru_pdf_result(parse_dir, result_payload)
                metadata.update(
                    {
                        "mineru_parse_status": summary["status"],
                        "markdown_path": summary.get("artifacts", {}).get("result.md"),
                        "content_list_path": summary.get("artifacts", {}).get("content_list.json"),
                        "parse_dir": str(parse_dir),
                        "completed_at": _now_iso(),
                    }
                )
                _write_json(metadata_path, metadata)
                return
            except Exception as exc:
                metadata.update(
                    {
                        "mineru_parse_status": "poll_failed",
                        "mineru_parse_error": str(exc),
                        "last_polled_at": _now_iso(),
                        "poll_attempt": attempt,
                    }
                )
                _write_json(metadata_path, metadata)

    metadata.update(
        {
            "mineru_parse_status": "timeout",
            "mineru_parse_error": f"MinerU result was not ready after {CHAT_PDF_PARSE_MAX_POLLS} polls.",
            "completed_at": _now_iso(),
        }
    )
    _write_json(metadata_path, metadata)


def _safe_attachment_filename(name: str, fallback: str) -> str:
    stem = Path(name or "").stem.strip()
    stem = re.sub(r"[^0-9A-Za-z._-]+", "_", stem).strip("._-")
    return stem[:64] or fallback


def _resolve_upload_type(filename: str, content_type: str, data_type: str) -> tuple[str, str, str]:
    declared_type = (content_type or "").strip().lower()
    payload_type = (data_type or "").strip().lower()
    suffix = Path(filename or "").suffix.lower()

    if declared_type in IMAGE_CONTENT_TYPES:
        return "image", declared_type, IMAGE_CONTENT_TYPES[declared_type]
    if payload_type in IMAGE_CONTENT_TYPES:
        return "image", payload_type, IMAGE_CONTENT_TYPES[payload_type]
    if suffix in {".jpg", ".jpeg", ".png", ".webp", ".gif"}:
        content = {
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
            ".webp": "image/webp",
            ".gif": "image/gif",
        }[suffix]
        return "image", content, IMAGE_CONTENT_TYPES[content]

    if declared_type in DOCUMENT_CONTENT_TYPES:
        return "document", declared_type, DOCUMENT_CONTENT_TYPES[declared_type]
    if payload_type in DOCUMENT_CONTENT_TYPES:
        return "document", payload_type, DOCUMENT_CONTENT_TYPES[payload_type]
    if suffix in DOCUMENT_SUFFIX_TYPES:
        content = DOCUMENT_SUFFIX_TYPES[suffix]
        return "document", content, DOCUMENT_CONTENT_TYPES[content]

    raise HTTPException(
        status_code=400,
        detail="Only images, PDF, Word, Markdown, TXT, CSV, JSON and RTF files are supported",
    )


def _decode_chat_attachment(filename: str, content_type: str, data_url: str) -> tuple[bytes, str, str, str]:
    match = DATA_URL_RE.match(data_url or "")
    if not match:
        raise HTTPException(status_code=400, detail="Only base64 data URLs are supported")

    kind, effective_type, ext = _resolve_upload_type(
        filename,
        content_type,
        match.group("mime") or "",
    )
    try:
        raw = base64.b64decode(match.group("data"), validate=True)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid base64 attachment data") from exc

    if not raw:
        raise HTTPException(status_code=400, detail="Attachment is empty")
    max_bytes = MAX_CHAT_IMAGE_BYTES if kind == "image" else MAX_CHAT_DOCUMENT_BYTES
    if len(raw) > max_bytes:
        limit_mb = max_bytes // (1024 * 1024)
        raise HTTPException(status_code=413, detail=f"Attachment exceeds {limit_mb} MB")

    fallback = "image" if kind == "image" else "document"
    safe_name = _safe_attachment_filename(filename, fallback)
    return raw, effective_type, f"{safe_name}{ext}", kind


def _decode_chat_image(filename: str, content_type: str, data_url: str) -> tuple[bytes, str, str]:
    raw, content_type, normalized_name, kind = _decode_chat_attachment(filename, content_type, data_url)
    if kind != "image":
        raise HTTPException(status_code=400, detail="Only image files are supported")
    return raw, content_type, normalized_name


async def _submit_pdf_attachment_to_mineru(
    path: Path,
    stored_name: str,
    parse_dir: Path,
    background_tasks: BackgroundTasks,
) -> dict:
    parse_dir.mkdir(parents=True, exist_ok=True)
    metadata: dict = {
        "mineru_api_base": MINERU_API_BASE,
        "mineru_submit_status": "skipped",
        "mineru_parse_status": "not_submitted",
        "parse_dir": str(parse_dir),
        "queue_policy": "direct_mineru_no_pdf2md_frontend_queue",
        "submitted_to_project_queue": False,
    }
    if not path.exists() or not path.is_file():
        metadata["mineru_submit_error"] = "PDF file is missing"
        _write_json(parse_dir / "metadata.json", metadata)
        return metadata

    data = {
        "backend": "hybrid-http-client",
        "parse_method": "auto",
        "formula_enable": "true",
        "table_enable": "true",
        "server_url": VLM_API_BASE,
        "return_md": "true",
        "return_middle_json": "true",
        "return_model_output": "true",
        "return_content_list": "true",
        "return_images": "true",
        "response_format_zip": "false",
        "return_original_file": "false",
        "lang_list": "ch",
    }
    try:
        timeout = httpx.Timeout(CHAT_PDF_PARSE_SUBMIT_TIMEOUT, connect=5.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            raw = path.read_bytes()
            response = await client.post(
                f"{MINERU_API_BASE}/tasks",
                data=data,
                files={"files": (stored_name, raw, "application/pdf")},
            )
        payload = response.json() if response.content else {}
        if response.is_success:
            task_id = payload.get("task_id")
            metadata.update(
                {
                    "mineru_submit_status": "submitted" if task_id else "submitted_without_task_id",
                    "mineru_parse_status": "pending" if task_id else "unknown",
                    "mineru_task_id": task_id,
                    "mineru_status_url": f"{MINERU_API_BASE}/tasks/{task_id}" if task_id else "",
                    "mineru_result_url": f"{MINERU_API_BASE}/tasks/{task_id}/result" if task_id else "",
                    "submitted_at": _now_iso(),
                }
            )
            _write_json(parse_dir / "metadata.json", metadata)
            if task_id:
                background_tasks.add_task(_poll_mineru_pdf_result, task_id, parse_dir)
        else:
            metadata.update(
                {
                    "mineru_submit_status": "failed",
                    "mineru_submit_error": payload.get("message") or payload.get("error") or response.text,
                    "mineru_submit_http_status": response.status_code,
                }
            )
            _write_json(parse_dir / "metadata.json", metadata)
    except Exception as exc:
        metadata.update(
            {
                "mineru_submit_status": "failed",
                "mineru_submit_error": str(exc),
            }
        )
        _write_json(parse_dir / "metadata.json", metadata)
    return metadata


def update_pet_and_achievements(sync_session: Session) -> list[AchievementResponse]:
    """Sync helper: update pet state and check achievements."""
    pet = sync_session.get(PetState, 1)
    apply_decay(pet)
    perform_action(pet, "chat")
    sync_session.add(InteractionLog(action="chat"))
    sync_session.add(pet)
    sync_session.commit()
    return check_achievements(sync_session)


@router.post("/chat/attachments", response_model=ChatAttachmentUploadResponse)
async def upload_chat_attachments(req: ChatAttachmentUploadRequest, background_tasks: BackgroundTasks):
    files = req.files or []
    if not files:
        raise HTTPException(status_code=400, detail="No files provided")
    if len(files) > MAX_CHAT_ATTACHMENT_COUNT:
        raise HTTPException(status_code=400, detail=f"Upload up to {MAX_CHAT_ATTACHMENT_COUNT} files per message")

    CHAT_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    attachments: list[ChatAttachment] = []
    for item in files:
        raw, content_type, normalized_name, kind = _decode_chat_attachment(
            item.filename,
            item.content_type,
            item.data_url,
        )
        attachment_id = uuid.uuid4().hex
        stored_name = f"{attachment_id}_{normalized_name}"
        target = CHAT_UPLOAD_DIR / stored_name
        target.write_bytes(raw)
        metadata = None
        if kind == "document" and content_type == "application/pdf":
            metadata = await _submit_pdf_attachment_to_mineru(
                target,
                stored_name,
                CHAT_PDF_PARSE_DIR / attachment_id,
                background_tasks,
            )
        attachments.append(
            ChatAttachment(
                id=attachment_id,
                filename=item.filename or normalized_name,
                content_type=content_type,
                size=len(raw),
                path=str(target),
                url=f"/api/chat/attachments/{stored_name}",
                kind=kind,
                metadata=metadata,
            )
        )
    return ChatAttachmentUploadResponse(attachments=attachments)


@router.get("/chat/attachments/{stored_name}")
async def get_chat_attachment(stored_name: str):
    if "/" in stored_name or "\\" in stored_name:
        raise HTTPException(status_code=404, detail="Attachment not found")
    path = CHAT_UPLOAD_DIR / stored_name
    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=404, detail="Attachment not found")
    return FileResponse(path)


@router.post("/chat", response_model=ChatResponse)
async def chat(
    req: ChatRequest,
    async_session: AsyncSession = Depends(get_async_session),
):
    control_reply = maybe_handle_model_control(req.message, "finsight_assistant")
    if control_reply:
        await save_message(async_session, "user", req.display_message or req.message, HERMES_SESSION_ID)
        await save_message(async_session, "assistant", control_reply, HERMES_SESSION_ID)
        return ChatResponse(reply=control_reply, new_achievements=[])

    reply = await collect_chat_reply(
        req.message,
        async_session,
        session_id=HERMES_SESSION_ID,
        profile="finsight_assistant",
        context=req.context,
        display_message=req.display_message,
        attachments=req.attachments,
    )

    # Update pet & achievements (sync DB)
    loop = asyncio.get_event_loop()
    with next(get_session()) as sync_session:
        new_achs = await loop.run_in_executor(
            None, update_pet_and_achievements, sync_session
        )

    return ChatResponse(reply=reply, new_achievements=[a.model_dump(mode="json") for a in new_achs])


@router.post("/chat/stream")
async def chat_stream(
    req: ChatRequest,
    request: Request,
    async_session: AsyncSession = Depends(get_async_session),
):
    async def done_payload() -> dict:
        loop = asyncio.get_event_loop()
        with next(get_session()) as sync_session:
            new_achs = await loop.run_in_executor(
                None, update_pet_and_achievements, sync_session
            )
        return {"new_achievements": [a.model_dump(mode="json") for a in new_achs]}

    async def event_generator() -> AsyncGenerator[dict, None]:
        control_reply = maybe_handle_model_control(req.message, "finsight_assistant")
        if control_reply:
            await save_message(async_session, "user", req.display_message or req.message, HERMES_SESSION_ID)
            await save_message(async_session, "assistant", control_reply, HERMES_SESSION_ID)
            yield {
                "event": "delta",
                "data": json.dumps({"content": control_reply}, ensure_ascii=False),
            }
            yield {
                "event": "done",
                "data": json.dumps({"new_achievements": []}, ensure_ascii=False),
            }
            return

        async for event in stream_chat_reply(
            req.message,
            request,
            async_session,
            session_id=HERMES_SESSION_ID,
            profile="finsight_assistant",
            context=req.context,
            display_message=req.display_message,
            attachments=req.attachments,
            done_payload_factory=done_payload,
        ):
            yield event

    return EventSourceResponse(event_generator())


@router.post("/chat/stop")
async def stop_chat():
    return await stop_active_run("finsight_assistant", HERMES_SESSION_ID)


@router.get("/chat/active")
async def active_chat():
    return get_active_run_snapshot("finsight_assistant", HERMES_SESSION_ID)


@router.get("/chat/active/stream")
async def active_chat_stream(request: Request, offset: int = 0):
    if not has_active_run("finsight_assistant", HERMES_SESSION_ID):
        raise HTTPException(status_code=404, detail="No active chat run")
    return EventSourceResponse(
        stream_active_run_events(
            request,
            profile="finsight_assistant",
            session_id=HERMES_SESSION_ID,
            offset=offset,
        )
    )


@router.get("/chat/history")
async def chat_history(
    limit: int = HISTORY_LIMIT,
    async_session: AsyncSession = Depends(get_async_session),
):
    return await chat_history_response(async_session, HERMES_SESSION_ID, limit=limit)


@router.get("/chat/sessions")
async def chat_sessions(
    async_session: AsyncSession = Depends(get_async_session),
):
    result = await async_session.exec(
        select(ChatMessage)
        .where(ChatMessage.session_id.startswith(HERMES_SESSION_PREFIX))
        .order_by(ChatMessage.id)
    )
    sessions: dict[str, dict] = {}
    for message in result.all():
        item = sessions.setdefault(
            message.session_id,
            {
                "session_id": message.session_id,
                "title": "",
                "preview": "",
                "message_count": 0,
                "first_message_at": message.created_at,
                "last_message_at": message.created_at,
                "current": message.session_id == HERMES_SESSION_ID,
            },
        )
        item["message_count"] += 1
        item["last_message_at"] = message.created_at
        item["preview"] = message.content[:120]
        if not item["title"] and message.role == "user":
            item["title"] = message.content[:48]

    sessions.setdefault(
        HERMES_SESSION_ID,
        {
            "session_id": HERMES_SESSION_ID,
            "title": "当前空会话",
            "preview": "",
            "message_count": 0,
            "first_message_at": None,
            "last_message_at": None,
            "current": True,
        },
    )
    for item in sessions.values():
        item["title"] = item["title"] or item["preview"] or "未命名会话"
        item["current"] = item["session_id"] == HERMES_SESSION_ID
    return sorted(
        sessions.values(),
        key=lambda item: item["last_message_at"] or item["first_message_at"] or datetime.min,
        reverse=True,
    )


@router.post("/chat/session")
async def create_session():
    global HERMES_SESSION_ID
    HERMES_SESSION_ID = f"finsight-assistant-{uuid.uuid4().hex[:8]}"
    return {"session_id": HERMES_SESSION_ID, "created": True}


@router.post("/chat/session/{session_id}")
async def switch_session(
    session_id: str,
    async_session: AsyncSession = Depends(get_async_session),
):
    global HERMES_SESSION_ID
    result = await async_session.exec(
        select(ChatMessage).where(ChatMessage.session_id == session_id).limit(1)
    )
    if not result.first() and session_id != HERMES_SESSION_ID:
        raise HTTPException(status_code=404, detail="Session not found")
    HERMES_SESSION_ID = session_id
    return {"session_id": HERMES_SESSION_ID, "current": True}


@router.delete("/chat/session")
async def reset_session(async_session: AsyncSession = Depends(get_async_session)):
    global HERMES_SESSION_ID
    result = await async_session.exec(
        select(ChatMessage).where(ChatMessage.session_id == HERMES_SESSION_ID)
    )
    for message in result.all():
        await async_session.delete(message)
    await async_session.commit()
    HERMES_SESSION_ID = f"finsight-assistant-{uuid.uuid4().hex[:8]}"
    return {"session_id": HERMES_SESSION_ID, "deleted": True}
