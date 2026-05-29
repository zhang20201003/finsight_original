import asyncio
import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from collections.abc import AsyncGenerator, Awaitable, Callable
from typing import Any

import httpx
from fastapi import Request
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from database import async_engine
from models import ChatMessage
from services.citation_links import append_missing_pdf_source_links
from services.hermes_client import HermesProfile, collect_run_result, create_run, stop_run, stream_run

HISTORY_LIMIT = 10
STREAM_TIMEOUT_SECONDS = 1800
READ_TIMEOUT_SECONDS = 1800
ANALYSIS_IDEMPOTENCY_WINDOW_SECONDS = 300
STOPPED_MESSAGE = "[已停止] 本次对话已停止，后台 Hermes run 已收到停止请求。"
TIMEOUT_MESSAGE = "[已停止] 本次对话超过网页聊天时限，已自动停止。长时间任务建议改用后台工作流。"
ORPHANED_RUN_MESSAGE = "[已停止] 后台 Hermes run 已不存在或已被网关清理，本地已结束该任务状态。"
ANALYSIS_DUPLICATE_MESSAGE = (
    "[已完成] 检测到这是刚刚处理过的同一条分析请求，系统没有再次创建后台 run。"
    "请查看上一条回复或已生成的报告；如需强制重建，请明确说明“强制重建”。"
)
RECENT_DUPLICATE_MESSAGE = (
    "[已处理] 检测到这是刚刚处理过的同一条请求，系统没有再次创建后台 run。"
    "请查看上一条回复；如需重新执行，请换一种明确的新指令。"
)
ANALYSIS_COMPLETED_MESSAGE = (
    "[已完成] 检测到当前公司年度分析报告已经通过验收，系统没有重复创建后台 run。"
    "如需覆盖重建，请明确说明“强制重建/覆盖重建”。"
)
OUTPUT_LOOP_STOP_MESSAGE = (
    "[已停止] 检测到智能体重复输出同一阶段，疑似进入文本循环。"
    "系统已停止本次 Hermes run；请从已生成文件或 .work 检查点继续，避免重复从头生成。"
)
HISTORY_LOOP_SANITIZED_MESSAGE = (
    "[系统已整理] 上一轮助手输出疑似进入循环，详细重复内容已从后续上下文中移除。"
    "请基于当前用户问题重新定位数据，不要沿用上一轮的逐页扫描或重复搜索过程。"
)
OUTPUT_LOOP_SAME_LINE_LIMIT = 10
OUTPUT_LOOP_TAIL_MIN_LINES = 24
OUTPUT_LOOP_TAIL_WINDOW = 40
OUTPUT_LOOP_UNIQUE_LIMIT = 4
OUTPUT_LOOP_SHORT_LINE_MAX = 140
OUTPUT_LOOP_TRIGGER_TERMS = (
    "继续执行",
    "让我继续",
    "报告生成",
    "HTML渲染",
    "完成HTML",
    "处理HTML",
    "脚本执行超时",
    "分步骤执行",
    "分步执行",
    "读取第",
    "继续读取",
    "逐页",
    "搜索",
    "关键词",
    "定位关键词",
    "search_files",
    "local_citations",
    "确认当前工作集",
    "重新确认",
)
PAGE_SCAN_LINE_RE = re.compile(
    r"(?:让我|我来|继续|现在|再|先)?[^。\n]{0,32}"
    r"(?:读取|查看|检查|打开|扫描|定位)[^。\n]{0,40}"
    r"第\s*(?P<page>\d{1,4})\s*页"
)
PAGE_SCAN_MIN_LINES = 8
PAGE_SCAN_TAIL_WINDOW = 80
PAGE_SCAN_CONTEXT_TERMS = (
    "商誉",
    "管理层讨论",
    "资产减值",
    "减值",
    "附注",
    "年报",
    "报告",
    "原文",
    "内容",
)
REPEATED_INTENT_MIN_LINES = 8
REPEATED_INTENT_TAIL_WINDOW = 32
REPEATED_INTENT_UNIQUE_LIMIT = 3
REPEATED_INTENT_TERMS = (
    "正确的方式",
    "搜索",
    "关键词",
    "定位",
    "search_files",
    "local_citations",
    "读取",
    "查看",
    "继续",
)
TOOL_FAILURE_STOP_MESSAGE = (
    "[已停止] 检测到智能体连续调用工具失败，疑似进入工具错误循环。"
    "系统已停止本次 Hermes run；请先修复路径、环境或输入条件后再重新执行。"
)
REPEATED_TOOL_CALL_STOP_MESSAGE = (
    "[已停止] 检测到智能体反复调用同一个工具且没有产生新回复，疑似进入工具调用循环。"
    "系统已停止本次 Hermes run；请缩小问题范围或新建会话后重试。"
)
RUN_FAILED_MESSAGE = "[失败] 后台 Hermes run 返回失败状态，系统已结束本次任务。"
RUN_CANCELLED_MESSAGE = "[已取消] 后台 Hermes run 已取消，系统已结束本次任务。"
CONSECUTIVE_TOOL_ERROR_LIMIT = 3
REPEATED_TOOL_CALL_LIMIT = 5
CONTEXT_HEADER = (
    "以下是本会话的默认上下文，只用于用户没有明确指定公司、证券代码、报告或主题时补全指代。"
    "如果用户问题或会话历史里指定了其他公司/代码/报告/行业/主题，或明显是在问通用问题，必须优先按用户问题和会话历史回答，不要强行套用默认公司。"
)
HERMES_PROFILE_DIRS: dict[HermesProfile, Path] = {
    "finsight_assistant": Path("/home/maoyd/.hermes/profiles/finsight_assistant"),
    "analysis": Path("/home/maoyd/.hermes/profiles/finsight_analysis"),
    "factchecker": Path("/home/maoyd/.hermes/profiles/finsight_factchecker"),
    "tracking": Path("/home/maoyd/.hermes/profiles/finsight_tracking"),
    "legal": Path("/home/maoyd/.hermes/profiles/finsight_legal"),
}
WIKI_ROOT = Path("/home/maoyd/wiki")
PROFILE_LABELS: dict[HermesProfile, str] = {
    "finsight_assistant": "通用助手",
    "analysis": "智能分析助手",
    "factchecker": "事实核查助手",
    "tracking": "跟踪助手",
    "legal": "法务助手",
}
DIAGNOSTIC_MAX_AGE_SECONDS = 30 * 60
FORCE_REBUILD_TERMS = ("强制重建", "覆盖重建", "强制重新生成", "重新计算", "--force")
ANALYSIS_REPORT_TERMS = (
    "分析报告",
    "年度分析",
    "年报分析",
    "财务诊断报告",
    "年度报告",
    "完整报告",
    "html",
    "markdown",
    ".html",
    ".md",
)
ANALYSIS_GENERATION_TERMS = (
    "生成",
    "重新生成",
    "重生成",
    "重建",
    "覆盖",
    "创建",
    "新建",
    "撰写",
    "编写",
    "写一份",
    "做一份",
    "出一份",
    "跑",
    "跑一遍",
    "执行",
    "启动",
    "开始",
    "续跑",
    "恢复",
    "渲染",
)
ANALYSIS_STATUS_TERMS = (
    "完成了吗",
    "完成了么",
    "是否完成",
    "生成了吗",
    "生成了么",
    "报告路径",
    "验收结果",
    "验收了吗",
    "进度",
)

@dataclass
class RecentRunRecord:
    message_hash: str
    reply: str
    created_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class ActiveRunState:
    profile: HermesProfile
    session_id: str
    run_id: str
    status: str = "running"
    content: str = ""
    events: list[dict[str, str]] = field(default_factory=list)
    progress: dict[str, Any] | None = None
    progress_signature: str | None = None
    started_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    error: str | None = None
    done_payload: dict[str, Any] | None = None
    stop_requested: bool = False
    message_hash: str | None = None
    consecutive_tool_errors: int = 0
    total_tool_errors: int = 0
    last_tool_error_tool: str | None = None
    last_tool_started_signature: str | None = None
    last_tool_error_signature: str | None = None
    last_tool_signature: str | None = None
    last_tool_label: str | None = None
    last_tool_preview: str | None = None
    consecutive_same_tool_calls: int = 0
    tool_events_since_delta: int = 0
    condition: asyncio.Condition = field(default_factory=asyncio.Condition)
    task: asyncio.Task | None = None


ACTIVE_RUNS: dict[tuple[HermesProfile, str], ActiveRunState] = {}
SESSION_DEFAULT_CONTEXTS: dict[tuple[HermesProfile, str], str] = {}
RECENT_COMPLETED_RUNS: dict[tuple[HermesProfile, str], RecentRunRecord] = {}


def _active_key(profile: HermesProfile, session_id: str) -> tuple[HermesProfile, str]:
    return (profile, session_id)


def _read_json_file(path: Path) -> Any | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _latest_hermes_session(profile: HermesProfile) -> Path | None:
    recent = _recent_hermes_sessions(profile, limit=1)
    return recent[0] if recent else None


def _profile_diagnostic_context(profile: HermesProfile, session_file: Path | None = None) -> dict[str, Any]:
    return {
        "scope": "profile",
        "profile": profile,
        "profile_label": PROFILE_LABELS.get(profile, profile),
        "session_file": str(session_file) if session_file else None,
    }


def _session_age_seconds(path: Path) -> float:
    return max(0.0, (datetime.utcnow() - datetime.utcfromtimestamp(path.stat().st_mtime)).total_seconds())


def _is_recent_diagnostic_session(path: Path) -> bool:
    return _session_age_seconds(path) <= DIAGNOSTIC_MAX_AGE_SECONDS


def _recent_hermes_sessions(profile: HermesProfile, *, limit: int = 20) -> list[Path]:
    profile_dir = HERMES_PROFILE_DIRS.get(profile)
    sessions_dir = profile_dir / "sessions" if profile_dir else None
    if not sessions_dir or not sessions_dir.exists():
        return []

    candidates = [path for path in sessions_dir.glob("*.json") if path.is_file()]
    if not candidates:
        return []
    return sorted(candidates, key=lambda path: path.stat().st_mtime, reverse=True)[:limit]


def _normalize_tool_output(content: Any) -> tuple[str | None, str]:
    raw = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
    status: str | None = None
    output = raw
    try:
        payload = json.loads(raw)
        if isinstance(payload, dict):
            status = str(payload.get("status") or "") or None
            output = str(payload.get("output") or payload.get("content") or raw)
    except Exception:
        pass
    return status, output.strip()


def _hash_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _force_rebuild_requested(message: str) -> bool:
    return any(term in message for term in FORCE_REBUILD_TERMS)


def _analysis_completed_guard_applies(message: str) -> bool:
    """Only short-circuit completed reports for report generation/status intents.

    The analysis chat often carries a default company context. That context is
    useful for resolving follow-up questions, but it must not turn every user
    message into a duplicate report-generation request.
    """
    normalized = re.sub(r"\s+", "", message).lower()
    if not normalized:
        return False
    if any(term in normalized for term in ANALYSIS_STATUS_TERMS):
        return True
    has_report_term = any(term in normalized for term in ANALYSIS_REPORT_TERMS)
    has_generation_term = any(term in normalized for term in ANALYSIS_GENERATION_TERMS)
    return has_report_term and has_generation_term


def _dedupe_hash(message: str, context: Any | None) -> str:
    if hasattr(context, "model_dump"):
        raw_context = context.model_dump(exclude_none=True)
    elif isinstance(context, dict):
        raw_context = context
    else:
        raw_context = None
    payload = {
        "message": re.sub(r"\s+", " ", message).strip(),
        "context": raw_context,
    }
    return _hash_text(json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str))


def _recent_duplicate_reply(profile: HermesProfile, session_id: str, message_hash: str) -> str | None:
    record = RECENT_COMPLETED_RUNS.get(_active_key(profile, session_id))
    if not record or record.message_hash != message_hash:
        return None
    age = datetime.utcnow() - record.created_at
    if age > timedelta(seconds=ANALYSIS_IDEMPOTENCY_WINDOW_SECONDS):
        return None
    fallback = ANALYSIS_DUPLICATE_MESSAGE if profile == "analysis" else RECENT_DUPLICATE_MESSAGE
    return record.reply or fallback


def _remember_completed_run(profile: HermesProfile, session_id: str, message_hash: str | None, reply: str) -> None:
    if not message_hash:
        return
    RECENT_COMPLETED_RUNS[_active_key(profile, session_id)] = RecentRunRecord(message_hash=message_hash, reply=reply)


PROGRESS_LINE_RE = re.compile(r"(?:\[[^\]]+\]\s*)?\[(?P<current>\d{1,3})/(?P<total>\d{1,3})\]\s*(?P<body>.+)")
PROGRESS_BAR_RE = re.compile(r"\s+\[[█░▓▒#=\-\s]{3,}\]\s*")


def _progress_signature(payload: dict[str, Any]) -> str:
    stable = {
        "status": payload.get("status"),
        "title": payload.get("title"),
        "detail": payload.get("detail"),
        "current": payload.get("current"),
        "total": payload.get("total"),
        "source": payload.get("source"),
        "tool": payload.get("tool"),
    }
    return _hash_text(json.dumps(stable, ensure_ascii=False, sort_keys=True))


def _progress_payload(
    *,
    status: str = "running",
    title: str,
    detail: str | None = None,
    current: int | None = None,
    total: int | None = None,
    source: str = "runtime",
    tool: str | None = None,
) -> dict[str, Any]:
    percent: int | None = None
    if total and total > 0 and current is not None:
        percent = max(0, min(100, round(current / total * 100)))
    elif status == "completed":
        percent = 100

    payload: dict[str, Any] = {
        "status": status,
        "title": title.strip() or "正在执行任务",
        "source": source,
        "updated_at": datetime.utcnow().isoformat(),
    }
    if detail:
        payload["detail"] = detail.strip()
    if current is not None:
        payload["current"] = current
    if total is not None:
        payload["total"] = total
    if percent is not None:
        payload["percent"] = percent
    if tool:
        payload["tool"] = tool
    return payload


def _extract_progress_from_text(text: str) -> dict[str, Any] | None:
    for raw_line in reversed(text.splitlines()[-12:]):
        line = raw_line.strip()
        if not line:
            continue
        match = PROGRESS_LINE_RE.search(line)
        if not match:
            continue

        current = int(match.group("current"))
        total = int(match.group("total"))
        body = match.group("body").strip()
        parts = PROGRESS_BAR_RE.split(body, maxsplit=1)
        title = parts[0].strip()
        detail = parts[1].strip() if len(parts) > 1 else ""
        status = "completed" if total > 0 and current >= total else "running"
        return _progress_payload(
            status=status,
            title=title,
            detail=detail or None,
            current=current,
            total=total,
            source="agent_output",
        )
    return None


def _normalize_output_loop_line(line: str) -> str:
    normalized = PROGRESS_BAR_RE.sub(" ", line.strip())
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return normalized.rstrip("。.!！")


def _line_looks_like_agent_status(line: str) -> bool:
    if not line or len(line) > OUTPUT_LOOP_SHORT_LINE_MAX:
        return False
    return any(term in line for term in OUTPUT_LOOP_TRIGGER_TERMS)


def _detect_repeated_output_loop(text: str) -> dict[str, Any] | None:
    lines = [
        normalized
        for raw_line in text.splitlines()
        if (normalized := _normalize_output_loop_line(raw_line))
    ]
    if len(lines) < OUTPUT_LOOP_TAIL_MIN_LINES:
        return None

    last_line = lines[-1]
    consecutive = 1
    for line in reversed(lines[:-1]):
        if line != last_line:
            break
        consecutive += 1

    if consecutive >= OUTPUT_LOOP_SAME_LINE_LIMIT and _line_looks_like_agent_status(last_line):
        return {
            "reason": "same_line_repeated",
            "sample": last_line[:120],
            "repeated_lines": consecutive,
            "unique_lines": 1,
        }

    tail = lines[-OUTPUT_LOOP_TAIL_WINDOW:]
    status_lines = [line for line in tail if _line_looks_like_agent_status(line)]
    min_status_lines = max(12, int(len(tail) * 0.65))
    if len(status_lines) < min_status_lines:
        return None

    unique_status_lines = set(status_lines)
    if len(unique_status_lines) > OUTPUT_LOOP_UNIQUE_LIMIT:
        return None

    return {
        "reason": "short_status_tail_repeated",
        "sample": status_lines[-1][:120],
        "repeated_lines": len(status_lines),
        "unique_lines": len(unique_status_lines),
    }


def _detect_linear_page_scan_loop(text: str) -> dict[str, Any] | None:
    """Catch "read page N, read page N+1..." loops.

    Repeating the same sentence is not the only failure mode. In the goodwill
    query the assistant changed only the page number, so the old guard never
    fired while the run kept burning turns.
    """
    lines = [
        normalized
        for raw_line in text.splitlines()
        if (normalized := _normalize_output_loop_line(raw_line))
    ]
    if len(lines) < PAGE_SCAN_MIN_LINES:
        return None

    scan_items: list[tuple[int, str]] = []
    for line in lines[-PAGE_SCAN_TAIL_WINDOW:]:
        match = PAGE_SCAN_LINE_RE.search(line)
        if not match:
            continue
        scan_items.append((int(match.group("page")), line))

    if len(scan_items) < PAGE_SCAN_MIN_LINES:
        return None

    recent = scan_items[-max(PAGE_SCAN_MIN_LINES, 16):]
    pages = [page for page, _line in recent]
    unique_pages = set(pages)
    if len(unique_pages) < PAGE_SCAN_MIN_LINES:
        return None

    longest_run = 1
    current_run = 1
    increasing_pairs = 0
    for previous, current in zip(pages, pages[1:]):
        if previous < current <= previous + 3:
            current_run += 1
            increasing_pairs += 1
        else:
            current_run = 1
        longest_run = max(longest_run, current_run)

    context_hits = sum(1 for _page, line in recent if any(term in line for term in PAGE_SCAN_CONTEXT_TERMS))
    if longest_run < PAGE_SCAN_MIN_LINES and increasing_pairs < PAGE_SCAN_MIN_LINES - 1:
        return None
    if context_hits < max(4, PAGE_SCAN_MIN_LINES // 2):
        return None

    return {
        "reason": "linear_page_scan_loop",
        "sample": recent[-1][1][:120],
        "repeated_lines": len(recent),
        "unique_lines": len(unique_pages),
        "page_start": min(unique_pages),
        "page_end": max(unique_pages),
    }


def _intent_loop_signature(line: str) -> str | None:
    if not line or len(line) > OUTPUT_LOOP_SHORT_LINE_MAX:
        return None
    if sum(1 for term in REPEATED_INTENT_TERMS if term in line) < 2:
        return None
    signature = re.sub(r"第\s*\d{1,4}\s*页", "第N页", line)
    signature = re.sub(r"\d{1,4}", "N", signature)
    signature = re.sub(r"\s+", "", signature)
    return signature[:96]


def _detect_repeated_intent_loop(text: str) -> dict[str, Any] | None:
    lines = [
        normalized
        for raw_line in text.splitlines()
        if (normalized := _normalize_output_loop_line(raw_line))
    ]
    if len(lines) < REPEATED_INTENT_MIN_LINES:
        return None

    signatures = [
        signature
        for line in lines[-REPEATED_INTENT_TAIL_WINDOW:]
        if (signature := _intent_loop_signature(line))
    ]
    if len(signatures) < REPEATED_INTENT_MIN_LINES:
        return None

    tail = signatures[-max(REPEATED_INTENT_MIN_LINES, 12):]
    unique = set(tail)
    if len(unique) > REPEATED_INTENT_UNIQUE_LIMIT:
        return None

    sample = next(
        (
            line
            for line in reversed(lines[-REPEATED_INTENT_TAIL_WINDOW:])
            if _intent_loop_signature(line)
        ),
        tail[-1],
    )
    return {
        "reason": "repeated_search_intent_loop",
        "sample": sample[:120],
        "repeated_lines": len(tail),
        "unique_lines": len(unique),
    }


def _detect_output_loop(text: str) -> dict[str, Any] | None:
    return (
        _detect_repeated_output_loop(text)
        or _detect_linear_page_scan_loop(text)
        or _detect_repeated_intent_loop(text)
    )


def _is_loop_polluted_assistant_message(content: str) -> bool:
    if not content:
        return False
    if (
        OUTPUT_LOOP_STOP_MESSAGE in content
        or TOOL_FAILURE_STOP_MESSAGE in content
        or REPEATED_TOOL_CALL_STOP_MESSAGE in content
    ):
        return True
    return _detect_output_loop(content) is not None


def _sanitize_assistant_history_reply(content: str) -> str:
    if not _is_loop_polluted_assistant_message(content):
        return content
    loop = _detect_output_loop(content) or {}
    details = [HISTORY_LOOP_SANITIZED_MESSAGE]
    if loop.get("reason"):
        details.append(f"循环类型：{loop['reason']}")
    if loop.get("sample"):
        details.append(f"样本：{loop['sample']}")
    return "\n".join(details)


def _diagnose_latest_hermes_session(profile: HermesProfile) -> dict[str, Any] | None:
    profile_dir = HERMES_PROFILE_DIRS.get(profile)
    if not profile_dir:
        return None

    profile_label = PROFILE_LABELS.get(profile, profile)
    gateway_state = _read_json_file(profile_dir / "gateway_state.json") or {}
    active_agents = int(gateway_state.get("active_agents") or 0)
    recent_sessions = _recent_hermes_sessions(profile)
    latest_session = recent_sessions[0] if recent_sessions else None
    if active_agents > 0:
        return {
            **_profile_diagnostic_context(profile, latest_session),
            "severity": "info",
            "issue": "external_run_active",
            "title": "后台仍在运行",
            "detail": f"{profile_label} 的 Hermes profile 显示仍有 {active_agents} 个活跃 agent，网页连接可能已断开，可稍后刷新或重新接入。",
            "recovery_action": "等待后台 run 完成，或通过停止按钮结束后重新发起任务。",
            "active_agents": active_agents,
        }

    if profile == "analysis":
        recovery = _latest_successful_analysis_recovery()
        if recovery:
            return recovery
    if not recent_sessions:
        return None

    for latest_session in recent_sessions:
        if not _is_recent_diagnostic_session(latest_session):
            continue
        session_data = _read_json_file(latest_session)
        if not isinstance(session_data, dict):
            continue

        messages = session_data.get("messages")
        if not isinstance(messages, list):
            continue

        for message in reversed(messages):
            if not isinstance(message, dict) or message.get("role") != "assistant":
                continue
            text_loop = _detect_output_loop(str(message.get("content") or ""))
            if text_loop:
                return {
                    **_profile_diagnostic_context(profile, latest_session),
                    "severity": "warning",
                    "issue": "text_output_loop_no_progress",
                    "title": "检测到输出循环",
                    "detail": (
                        f"最近一次 {profile_label} 回复在“{text_loop['sample']}”附近反复输出或逐页扫描，"
                        f"命中行 {text_loop['repeated_lines']} 行、不同形态 "
                        f"{text_loop['unique_lines']} 个；说明模型停留在检索过程，没有继续产生可验证结论。"
                    ),
                    "recovery_action": "从 .work 检查点或已生成文件续跑；必要时使用确定性渲染/验收脚本，而不是继续让模型重复叙述。",
                    "active_agents": active_agents,
                    "last_updated": session_data.get("last_updated"),
                }
            break

        tool_events: list[tuple[str, str | None, str]] = []
        max_tool_iteration_notice = False
        for message in messages[-40:]:
            if not isinstance(message, dict):
                continue
            if message.get("role") == "tool":
                status, output = _normalize_tool_output(message.get("content"))
                tool_events.append((str(message.get("name") or "unknown"), status, output))
            elif message.get("role") == "user" and "maximum number of tool-calling iterations" in str(message.get("content") or ""):
                max_tool_iteration_notice = True

        repeated_count = 0
        repeated_tool = ""
        repeated_output = ""
        if tool_events:
            repeated_tool, last_status, repeated_output = tool_events[-1]
            for tool_name, status, output in reversed(tool_events):
                if tool_name == repeated_tool and status == last_status and output == repeated_output:
                    repeated_count += 1
                else:
                    break

        if repeated_count >= 3 or max_tool_iteration_notice:
            output_hash = _hash_text(repeated_output) if repeated_output else None
            return {
                **_profile_diagnostic_context(profile, latest_session),
                "severity": "warning",
                "issue": "tool_loop_no_progress",
                "title": "工具循环已中断",
                "detail": (
                    f"最近一次 {profile_label} run 没有活跃进程，且 {repeated_tool or '工具'} 连续 "
                    f"{repeated_count or '多'} 次返回相同结果，系统随后触发工具调用上限。"
                ),
                "recovery_action": "从 .work 检查点续跑，或直接进入渲染、溯源修复和质量验收阶段。",
                "active_agents": active_agents,
                "last_repeated_tool": repeated_tool or None,
                "last_repeated_output_hash": output_hash,
                "last_updated": session_data.get("last_updated"),
            }

    return None


def _latest_successful_analysis_recovery() -> dict[str, Any] | None:
    analysis_root = Path("/home/maoyd/wiki/companies")
    if not analysis_root.exists():
        return None
    candidates = [
        path
        for path in analysis_root.glob("*/analysis/.work/*/recovery_result.json")
        if path.is_file()
    ]
    if not candidates:
        return None
    latest = max(candidates, key=lambda path: path.stat().st_mtime)
    payload = _read_json_file(latest)
    if not isinstance(payload, dict) or not payload.get("ok"):
        return None
    files = payload.get("files") if isinstance(payload.get("files"), dict) else {}
    validation = payload.get("validation") if isinstance(payload.get("validation"), dict) else {}
    metrics = validation.get("metrics") if isinstance(validation.get("metrics"), dict) else {}
    return {
        "scope": "profile",
        "profile": "analysis",
        "profile_label": PROFILE_LABELS["analysis"],
        "severity": "info",
        "issue": "last_recovery_completed",
        "title": "最近一次恢复已完成",
        "detail": (
            f"确定性恢复流程已通过验收：json_sections={metrics.get('json_sections', '未返回')}，"
            f"markdown_h2={metrics.get('markdown_h2', '未返回')}，"
            f"html_h2={metrics.get('html_h2', '未返回')}，"
            f"api_pdf_links={metrics.get('api_pdf_links', '未返回')}。"
        ),
        "recovery_action": "可以打开恢复生成的 HTML/MD/JSON；后续分析任务若遇到检查点不完整，应继续使用 recover_report_from_workdir.py。",
        "recovery_result": str(latest),
        "html": files.get("html"),
        "last_updated": datetime.fromtimestamp(latest.stat().st_mtime).isoformat(),
    }


async def _append_state_event(
    state: ActiveRunState,
    event_name: str,
    payload: dict[str, Any],
) -> None:
    if event_name == "delta":
        state.content += str(payload.get("content", ""))
    elif event_name == "done":
        state.status = "completed"
        state.done_payload = payload
    elif event_name == "error":
        state.status = "failed"
        state.error = str(payload.get("message") or payload.get("content") or "Unknown error")

    state.updated_at = datetime.utcnow()
    event = {
        "event": event_name,
        "data": json.dumps(payload, ensure_ascii=False),
    }
    async with state.condition:
        state.events.append(event)
        state.condition.notify_all()


async def _append_progress_event(state: ActiveRunState, payload: dict[str, Any]) -> None:
    signature = _progress_signature(payload)
    if signature == state.progress_signature:
        return
    state.progress = payload
    state.progress_signature = signature
    await _append_state_event(state, "progress", payload)


def _trim_tool_preview(value: Any, limit: int = 280) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    return text if len(text) <= limit else f"{text[:limit]}..."


def get_active_run_snapshot(profile: HermesProfile, session_id: str) -> dict[str, Any]:
    state = ACTIVE_RUNS.get(_active_key(profile, session_id))
    if not state:
        snapshot: dict[str, Any] = {"running": False}
        diagnostic = _diagnose_latest_hermes_session(profile)
        if diagnostic:
            snapshot["diagnostic"] = diagnostic
        return snapshot

    return {
        "running": state.status == "running",
        "status": state.status,
        "run_id": state.run_id,
        "session_id": state.session_id,
        "content": state.content,
        "progress": state.progress,
        "event_count": len(state.events),
        "started_at": state.started_at.isoformat(),
        "updated_at": state.updated_at.isoformat(),
        "error": state.error,
    }


def has_active_run(profile: HermesProfile, session_id: str) -> bool:
    state = ACTIVE_RUNS.get(_active_key(profile, session_id))
    return bool(state and state.status == "running")


async def stream_active_run_events(
    request: Request,
    *,
    profile: HermesProfile,
    session_id: str,
    offset: int = 0,
) -> AsyncGenerator[dict[str, str], None]:
    state = ACTIVE_RUNS.get(_active_key(profile, session_id))
    if not state:
        return

    next_index = max(0, offset)
    while True:
        if await request.is_disconnected():
            return

        async with state.condition:
            if next_index >= len(state.events) and state.status == "running":
                try:
                    await asyncio.wait_for(state.condition.wait(), timeout=2.0)
                except asyncio.TimeoutError:
                    pass

            pending = state.events[next_index:]
            is_terminal = state.status != "running"

        for event in pending:
            yield event
            next_index += 1

        if is_terminal and next_index >= len(state.events):
            return


def normalize_history(messages: list[ChatMessage], limit: int = HISTORY_LIMIT) -> list[dict]:
    normalized: list[dict] = []
    for message in messages:
        if message.role not in {"user", "assistant"}:
            continue
        content = message.content
        if message.role == "assistant":
            content = _sanitize_assistant_history_reply(content)
        item = {"role": message.role, "content": content}
        if normalized and normalized[-1]["role"] == message.role:
            normalized[-1] = item
        else:
            normalized.append(item)

    while normalized and normalized[0]["role"] != "user":
        normalized.pop(0)
    return normalized[-limit:]


async def load_history(
    async_session: AsyncSession,
    session_id: str,
    *,
    limit: int = HISTORY_LIMIT,
) -> list[dict]:
    result = await async_session.exec(
        select(ChatMessage)
        .where(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.id.desc())
        .limit(limit * 3)
    )
    return normalize_history(list(reversed(result.all())), limit=limit)


async def save_message(
    async_session: AsyncSession,
    role: str,
    content: str,
    session_id: str,
) -> None:
    msg = ChatMessage(role=role, content=content, session_id=session_id)
    async_session.add(msg)
    await async_session.commit()


async def save_message_in_background(role: str, content: str, session_id: str) -> None:
    async with AsyncSession(async_engine) as async_session:
        await save_message(async_session, role, content, session_id)


def _clean_context_value(value: Any) -> str:
    return str(value).replace("\n", " ").strip()


def _context_dict(context: Any | None) -> dict[str, Any]:
    if hasattr(context, "model_dump"):
        raw = context.model_dump(exclude_none=True)
    elif isinstance(context, dict):
        raw = context
    else:
        raw = {}
    return raw if isinstance(raw, dict) else {}


def _context_company(context: Any | None) -> dict[str, Any]:
    raw = _context_dict(context)
    company = raw.get("company")
    return company if isinstance(company, dict) else {}


def _analysis_completed_artifacts(context: Any | None) -> dict[str, str] | None:
    company = _context_company(context)
    company_dir_value = str(company.get("dir") or "").strip()
    code = str(company.get("code") or "").strip()
    name = str(company.get("name") or "").strip()

    company_dir: Path | None = None
    if company_dir_value:
        candidate = Path(company_dir_value)
        if not candidate.is_absolute():
            candidate = WIKI_ROOT / candidate
        if candidate.exists():
            company_dir = candidate
    if not company_dir and code:
        matches = sorted((WIKI_ROOT / "companies").glob(f"{code}-*"))
        if matches:
            company_dir = matches[0]
    if not company_dir or not company_dir.exists():
        return None

    stock_code = code or company_dir.name.split("-", 1)[0]
    short_name = name or (company_dir.name.split("-", 1)[1] if "-" in company_dir.name else company_dir.name)
    analysis_dir = company_dir / "analysis"
    prefix = analysis_dir / f"{stock_code}-{short_name}-2025-analysis"
    files = {
        "md": prefix.with_suffix(".md"),
        "json": prefix.with_suffix(".json"),
        "html": prefix.with_suffix(".html"),
    }
    if not all(path.exists() for path in files.values()):
        return None

    work_dir = analysis_dir / ".work" / prefix.name
    validation = _read_json_file(work_dir / "final_validation.json")
    if not isinstance(validation, dict) or not validation.get("ok"):
        return None
    return {key: str(path) for key, path in files.items()} | {"validation": str(work_dir / "final_validation.json")}


def _analysis_completion_reply(context: Any | None) -> str | None:
    artifacts = _analysis_completed_artifacts(context)
    if not artifacts:
        return None
    return (
        f"{ANALYSIS_COMPLETED_MESSAGE}\n\n"
        f"Markdown：{artifacts['md']}\n"
        f"HTML：{artifacts['html']}\n"
        f"验收结果：{artifacts['validation']}"
    )


def _analysis_completion_guard_input(message: str, artifacts: dict[str, str]) -> str:
    return (
        "后端已做确定性检查：当前公司年度分析报告已经存在，且 final_validation.json 显示验收通过。\n"
        "这不是要求你机械复述固定模板，而是给你的事实约束。请先理解用户这次具体在问什么，再自然回答。\n\n"
        "回复要求：\n"
        "1. 不要启动、建议启动或模拟启动完整报告生成流程；除非用户明确说“强制重建/覆盖重建”。\n"
        "2. 如果用户是在问是否完成、报告在哪、能否生成，说明报告已完成，并给出相关路径。\n"
        "3. 如果用户是在表达困惑或追问原因，要解释为什么系统没有重复生成，以及接下来可以怎么问。\n"
        "4. 语气要像分析助手在思考后回应，不要输出固定模板，不要声称创建了后台生成 run。\n"
        "5. 回答保持简洁。\n\n"
        f"Markdown 路径：{artifacts['md']}\n"
        f"HTML 路径：{artifacts['html']}\n"
        f"验收结果路径：{artifacts['validation']}\n\n"
        f"用户原始问题：{message}"
    )


def format_chat_context(context: Any | None) -> str | None:
    if not context:
        return None

    raw = _context_dict(context)
    if not raw:
        return None

    lines: list[str] = []
    lines.append(f"- Wiki 根目录: {WIKI_ROOT}")
    lines.append("- 路径规则: 所有 wiki/company/report 路径必须使用绝对路径，不得从 .hermes 或 profile home 推断。")
    company = raw.get("company") or {}
    report = raw.get("report") or {}
    page = raw.get("page") or {}

    company_parts: list[str] = []
    if company.get("name"):
        company_parts.append(_clean_context_value(company["name"]))
    if company.get("code"):
        company_parts.append(f"代码 {_clean_context_value(company['code'])}")
    if company.get("dir"):
        company_parts.append(f"目录 {_clean_context_value(company['dir'])}")
    if company_parts:
        lines.append(f"- 当前公司: {' / '.join(company_parts)}")

    report_parts: list[str] = []
    if report.get("title"):
        report_parts.append(_clean_context_value(report["title"]))
    if report.get("type"):
        report_parts.append(f"类型 {_clean_context_value(report['type'])}")
    if report.get("filename"):
        report_parts.append(f"文件 {_clean_context_value(report['filename'])}")
    if report.get("mtime"):
        report_parts.append(f"更新时间 {_clean_context_value(report['mtime'])}")
    if report.get("url"):
        report_parts.append(f"URL {_clean_context_value(report['url'])}")
    if report_parts:
        lines.append(f"- 当前报告: {' / '.join(report_parts)}")

    if page.get("title"):
        lines.append(f"- 当前页面: {_clean_context_value(page['title'])}")

    if not lines:
        return None

    return "\n".join([CONTEXT_HEADER, *lines])


def get_session_default_context(
    profile: HermesProfile,
    session_id: str,
    context: Any | None = None,
    *,
    allow_initialize: bool = False,
) -> str | None:
    key = _active_key(profile, session_id)
    if key in SESSION_DEFAULT_CONTEXTS:
        return SESSION_DEFAULT_CONTEXTS[key]

    if not allow_initialize:
        return None

    formatted_context = format_chat_context(context)
    if formatted_context:
        SESSION_DEFAULT_CONTEXTS[key] = formatted_context
    return formatted_context


def build_session_contextual_input(
    message: str,
    *,
    profile: HermesProfile,
    session_id: str,
    context: Any | None = None,
    allow_initialize: bool = False,
) -> str:
    default_context = get_session_default_context(
        profile,
        session_id,
        context,
        allow_initialize=allow_initialize,
    )
    if not default_context:
        return message
    return f"{default_context}\n\n用户问题：{message}"


def hermes_timeout() -> httpx.Timeout:
    return httpx.Timeout(
        READ_TIMEOUT_SECONDS,
        connect=10.0,
        read=READ_TIMEOUT_SECONDS,
    )


async def collect_chat_reply(
    message: str,
    async_session: AsyncSession,
    *,
    session_id: str,
    profile: HermesProfile,
    context: Any | None = None,
    display_message: str | None = None,
    history_limit: int = HISTORY_LIMIT,
) -> str:
    message_hash = _dedupe_hash(message, context)
    duplicate_reply = _recent_duplicate_reply(profile, session_id, message_hash)
    if duplicate_reply:
        return duplicate_reply

    completed_guard_input: str | None = None
    if profile == "analysis" and not _force_rebuild_requested(message) and _analysis_completed_guard_applies(message):
        completed_artifacts = _analysis_completed_artifacts(context)
        if completed_artifacts:
            completed_guard_input = _analysis_completion_guard_input(message, completed_artifacts)

    history = await load_history(async_session, session_id, limit=history_limit)
    await save_message(async_session, "user", (display_message or message).strip() or message, session_id)

    run_id = await create_run(
        build_session_contextual_input(
            completed_guard_input or message,
            profile=profile,
            session_id=session_id,
            context=context,
            allow_initialize=not history,
        ),
        history,
        profile=profile,
    )
    state = ActiveRunState(profile=profile, session_id=session_id, run_id=run_id)
    state.message_hash = message_hash
    ACTIVE_RUNS[_active_key(profile, session_id)] = state
    try:
        reply = await asyncio.wait_for(
            collect_run_result(run_id, profile=profile, timeout=hermes_timeout()),
            timeout=STREAM_TIMEOUT_SECONDS,
        )
    except (asyncio.TimeoutError, httpx.TimeoutException):
        await stop_run(run_id, profile=profile)
        reply = TIMEOUT_MESSAGE
    finally:
        ACTIVE_RUNS.pop(_active_key(profile, session_id), None)

    reply = append_missing_pdf_source_links(reply)
    await save_message(async_session, "assistant", reply, session_id)
    _remember_completed_run(profile, session_id, message_hash, reply)
    return reply


async def _collect_stream_run(
    state: ActiveRunState,
    done_payload_factory: Callable[[], Awaitable[dict]] | None,
) -> None:
    full_reply = ""
    failed = False
    loop_detected = False
    try:
        await _append_progress_event(
            state,
            _progress_payload(
                status="running",
                title="任务已启动",
                detail="正在连接智能体并准备执行",
                current=0,
                total=1,
            ),
        )
        async with asyncio.timeout(STREAM_TIMEOUT_SECONDS):
            async for ev in stream_run(state.run_id, profile=state.profile, timeout=hermes_timeout()):
                if ev.type == "delta":
                    full_reply += ev.text
                    state.tool_events_since_delta = 0
                    state.consecutive_same_tool_calls = 0
                    await _append_state_event(state, "delta", {"content": ev.text})
                    progress = _extract_progress_from_text(full_reply)
                    if progress:
                        await _append_progress_event(state, progress)
                    text_loop = _detect_output_loop(full_reply)
                    if text_loop:
                        loop_detected = True
                        failed = True
                        state.stop_requested = True
                        try:
                            await stop_run(state.run_id, profile=state.profile)
                        except Exception:
                            pass
                        loop_delta = (
                            f"\n\n{OUTPUT_LOOP_STOP_MESSAGE}\n\n"
                            f"循环样本：{text_loop['sample']}\n"
                            f"重复状态行：{text_loop['repeated_lines']}，"
                            f"不同状态行：{text_loop['unique_lines']}"
                        )
                        full_reply = f"{full_reply}{loop_delta}"
                        await _append_progress_event(
                            state,
                            _progress_payload(
                                status="error",
                                title="检测到重复输出",
                                detail=(
                                    f"智能体反复输出“{text_loop['sample']}”，"
                                    "已自动停止本次运行"
                                ),
                                source="runtime",
                            ),
                        )
                        await _append_state_event(state, "delta", {"content": loop_delta})
                        await _append_state_event(
                            state,
                            "error",
                            {
                                "message": OUTPUT_LOOP_STOP_MESSAGE,
                                "reason": text_loop["reason"],
                                "sample": text_loop["sample"],
                            },
                        )
                        break
                elif ev.type == "tool.started":
                    tool_label = ev.tool or "工具"
                    preview = ev.preview or ""
                    tool_signature = _hash_text(f"{tool_label}\n{preview}")
                    state.last_tool_started_signature = tool_signature
                    state.tool_events_since_delta += 1
                    if tool_signature == state.last_tool_signature:
                        state.consecutive_same_tool_calls += 1
                    else:
                        state.consecutive_same_tool_calls = 1
                        state.last_tool_signature = tool_signature
                        state.last_tool_label = tool_label
                        state.last_tool_preview = preview[:220] if preview else ""
                    await _append_progress_event(
                        state,
                        _progress_payload(
                            status="running",
                            title=f"正在执行 {tool_label}",
                            detail=preview[:180] if preview else "智能体正在调用工具",
                            source="tool",
                            tool=tool_label,
                        ),
                    )
                    await _append_state_event(
                        state,
                        "tool",
                        {"status": "started", "tool": ev.tool, "preview": ev.preview},
                    )
                    if (
                        state.consecutive_same_tool_calls >= REPEATED_TOOL_CALL_LIMIT
                        and state.tool_events_since_delta >= REPEATED_TOOL_CALL_LIMIT
                    ):
                        failed = True
                        state.stop_requested = True
                        try:
                            await stop_run(state.run_id, profile=state.profile)
                        except Exception:
                            pass
                        repeated_delta = (
                            f"\n\n{REPEATED_TOOL_CALL_STOP_MESSAGE}\n\n"
                            f"重复工具：{tool_label}\n"
                            f"重复次数：{state.consecutive_same_tool_calls}\n"
                            f"工具输入预览：{state.last_tool_preview or '未返回'}"
                        )
                        full_reply = f"{full_reply}{repeated_delta}" if full_reply else repeated_delta.strip()
                        await _append_progress_event(
                            state,
                            _progress_payload(
                                status="error",
                                title="检测到工具调用循环",
                                detail=f"{tool_label} 连续重复调用 {state.consecutive_same_tool_calls} 次，已自动停止",
                                source="runtime",
                                tool=tool_label,
                            ),
                        )
                        await _append_state_event(state, "delta", {"content": repeated_delta})
                        await _append_state_event(
                            state,
                            "error",
                            {
                                "message": REPEATED_TOOL_CALL_STOP_MESSAGE,
                                "reason": "repeated_tool_calls_without_delta",
                                "tool": tool_label,
                                "count": state.consecutive_same_tool_calls,
                            },
                        )
                        break
                elif ev.type == "tool.completed":
                    state.tool_events_since_delta += 1
                    tool_label = ev.tool or "工具"
                    tool_signature = state.last_tool_started_signature or _hash_text(tool_label)
                    if ev.error:
                        if tool_signature == state.last_tool_error_signature:
                            state.consecutive_tool_errors += 1
                        else:
                            state.consecutive_tool_errors = 1
                            state.last_tool_error_signature = tool_signature
                        state.total_tool_errors += 1
                        state.last_tool_error_tool = tool_label
                    else:
                        state.consecutive_tool_errors = 0
                        state.last_tool_error_signature = None
                    await _append_progress_event(
                        state,
                        _progress_payload(
                            status="error" if ev.error else "running",
                            title=f"{tool_label} 执行{'异常' if ev.error else '完成'}",
                            detail=f"耗时 {ev.duration:.1f}s" if isinstance(ev.duration, (int, float)) else None,
                            source="tool",
                            tool=tool_label,
                        ),
                    )
                    await _append_state_event(
                        state,
                        "tool",
                        {
                            "status": "completed",
                            "tool": ev.tool,
                            "duration": ev.duration,
                            "error": ev.error,
                        },
                    )
                    if ev.error and state.consecutive_tool_errors >= CONSECUTIVE_TOOL_ERROR_LIMIT:
                        failed = True
                        state.stop_requested = True
                        try:
                            await stop_run(state.run_id, profile=state.profile)
                        except Exception:
                            pass
                        failure_delta = (
                            f"\n\n{TOOL_FAILURE_STOP_MESSAGE}\n\n"
                            f"连续失败工具：{tool_label}\n"
                            f"连续失败次数：{state.consecutive_tool_errors}"
                        )
                        full_reply = f"{full_reply}{failure_delta}" if full_reply else failure_delta.strip()
                        await _append_progress_event(
                            state,
                            _progress_payload(
                                status="error",
                                title="检测到工具错误循环",
                                detail=f"{tool_label} 连续失败 {state.consecutive_tool_errors} 次，已自动停止",
                                source="runtime",
                                tool=tool_label,
                            ),
                        )
                        await _append_state_event(state, "delta", {"content": failure_delta})
                        await _append_state_event(
                            state,
                            "error",
                            {
                                "message": TOOL_FAILURE_STOP_MESSAGE,
                                "reason": "consecutive_tool_errors",
                                "tool": tool_label,
                                "count": state.consecutive_tool_errors,
                            },
                        )
                        break
                elif ev.type == "reasoning":
                    await _append_state_event(state, "reasoning", {"text": ev.text})
                    await _append_progress_event(
                        state,
                        _progress_payload(
                            status="running",
                            title="正在推理",
                            detail=ev.text[:180] if ev.text else None,
                            source="reasoning",
                        ),
                    )
                elif ev.type == "done":
                    if loop_detected:
                        break
                    if ev.text and not full_reply:
                        full_reply = ev.text
                        await _append_state_event(state, "delta", {"content": ev.text})
                    elif ev.text and ev.text.startswith(full_reply):
                        suffix = ev.text[len(full_reply):]
                        if suffix:
                            full_reply = ev.text
                            await _append_state_event(state, "delta", {"content": suffix})
                    break
                elif ev.type in {"failed", "cancelled"}:
                    failed = True
                    status_message = RUN_FAILED_MESSAGE if ev.type == "failed" else RUN_CANCELLED_MESSAGE
                    detail = _trim_tool_preview(ev.text, 600)
                    failure_delta = f"\n\n{status_message}"
                    if detail:
                        failure_delta = f"{failure_delta}\n\n{detail}"
                    full_reply = f"{full_reply}{failure_delta}" if full_reply else failure_delta.strip()
                    await _append_progress_event(
                        state,
                        _progress_payload(
                            status="error" if ev.type == "failed" else "stopped",
                            title="任务失败" if ev.type == "failed" else "任务已取消",
                            detail=detail or status_message,
                            source="runtime",
                        ),
                    )
                    await _append_state_event(state, "delta", {"content": failure_delta})
                    await _append_state_event(
                        state,
                        "error",
                        {"message": status_message, "reason": f"run_{ev.type}", "detail": detail},
                    )
                    break
    except asyncio.TimeoutError:
        await stop_run(state.run_id, profile=state.profile)
        timeout_delta = f"\n\n{TIMEOUT_MESSAGE}" if full_reply else TIMEOUT_MESSAGE
        full_reply = f"{full_reply}{timeout_delta}" if full_reply else timeout_delta
        await _append_progress_event(
            state,
            _progress_payload(
                status="error",
                title="任务超时",
                detail=TIMEOUT_MESSAGE,
                source="runtime",
            ),
        )
        await _append_state_event(state, "delta", {"content": timeout_delta})
    except httpx.TimeoutException:
        await stop_run(state.run_id, profile=state.profile)
        timeout_delta = f"\n\n{TIMEOUT_MESSAGE}" if full_reply else TIMEOUT_MESSAGE
        full_reply = f"{full_reply}{timeout_delta}" if full_reply else timeout_delta
        await _append_progress_event(
            state,
            _progress_payload(
                status="error",
                title="任务超时",
                detail=TIMEOUT_MESSAGE,
                source="runtime",
            ),
        )
        await _append_state_event(state, "delta", {"content": timeout_delta})
    except Exception as exc:
        failed = True
        error_text = f"\n\n[错误] {exc}"
        full_reply = f"{full_reply}{error_text}" if full_reply else error_text.strip()
        await _append_progress_event(
            state,
            _progress_payload(
                status="error",
                title="任务异常",
                detail=str(exc),
                source="runtime",
            ),
        )
        await _append_state_event(state, "delta", {"content": error_text})
        await _append_state_event(state, "error", {"message": str(exc)})
    finally:
        try:
            if state.stop_requested and not full_reply:
                full_reply = STOPPED_MESSAGE
                await _append_progress_event(
                    state,
                    _progress_payload(
                        status="stopped",
                        title="任务已停止",
                        detail=STOPPED_MESSAGE,
                        source="runtime",
                    ),
                )
                await _append_state_event(state, "delta", {"content": STOPPED_MESSAGE})

            if full_reply:
                history_reply = _sanitize_assistant_history_reply(full_reply) if failed else full_reply
                reply = append_missing_pdf_source_links(history_reply)
                citation_addition = reply[len(history_reply):]
                if citation_addition and not failed:
                    full_reply = reply
                    await _append_state_event(state, "delta", {"content": citation_addition})
                await save_message_in_background("assistant", reply, state.session_id)
                _remember_completed_run(state.profile, state.session_id, state.message_hash, reply)

            if not failed:
                try:
                    done_payload = await done_payload_factory() if done_payload_factory else {"new_achievements": []}
                except Exception as exc:
                    done_payload = {"new_achievements": [], "warning": str(exc)}
                await _append_progress_event(
                    state,
                    _progress_payload(
                        status="completed",
                        title="任务完成",
                        detail="结果已写入对话并同步历史记录",
                        current=1,
                        total=1,
                    ),
                )
                await _append_state_event(state, "done", done_payload)
        finally:
            ACTIVE_RUNS.pop(_active_key(state.profile, state.session_id), None)


async def stream_chat_reply(
    message: str,
    request: Request,
    async_session: AsyncSession,
    *,
    session_id: str,
    profile: HermesProfile,
    context: Any | None = None,
    display_message: str | None = None,
    history_limit: int = HISTORY_LIMIT,
    done_payload_factory: Callable[[], Awaitable[dict]] | None = None,
) -> AsyncGenerator[dict, None]:
    message_hash = _dedupe_hash(message, context)

    if has_active_run(profile, session_id):
        async for event in stream_active_run_events(
            request,
            profile=profile,
            session_id=session_id,
        ):
            yield event
        return

    duplicate_reply = _recent_duplicate_reply(profile, session_id, message_hash)
    if duplicate_reply:
        yield {"event": "delta", "data": json.dumps({"content": duplicate_reply}, ensure_ascii=False)}
        yield {"event": "done", "data": json.dumps({"new_achievements": [], "deduped": True}, ensure_ascii=False)}
        return

    completed_guard_input: str | None = None
    completed_guard_active = False
    if profile == "analysis" and not _force_rebuild_requested(message) and _analysis_completed_guard_applies(message):
        completed_artifacts = _analysis_completed_artifacts(context)
        if completed_artifacts:
            completed_guard_active = True
            completed_guard_input = _analysis_completion_guard_input(message, completed_artifacts)

    history = await load_history(async_session, session_id, limit=history_limit)
    await save_message(async_session, "user", (display_message or message).strip() or message, session_id)

    run_id = await create_run(
        build_session_contextual_input(
            completed_guard_input or message,
            profile=profile,
            session_id=session_id,
            context=context,
            allow_initialize=not history,
        ),
        history,
        profile=profile,
    )
    state = ActiveRunState(profile=profile, session_id=session_id, run_id=run_id)
    state.message_hash = message_hash
    ACTIVE_RUNS[_active_key(profile, session_id)] = state
    await _append_state_event(state, "run", {"run_id": run_id})
    async def guarded_done_payload() -> dict:
        if completed_guard_active:
            return {"new_achievements": [], "stage": "already_completed_llm_reply", "deduped": True}
        return await done_payload_factory() if done_payload_factory else {"new_achievements": []}

    state.task = asyncio.create_task(_collect_stream_run(state, guarded_done_payload))

    async for event in stream_active_run_events(
        request,
        profile=profile,
        session_id=session_id,
    ):
        yield event


async def stop_active_run(profile: HermesProfile, session_id: str) -> dict:
    state = ACTIVE_RUNS.get(_active_key(profile, session_id))
    if not state:
        return {"stopped": False, "detail": "No active Hermes run"}
    state.stop_requested = True
    try:
        result = await stop_run(state.run_id, profile=profile)
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            await _append_progress_event(
                state,
                _progress_payload(
                    status="stopped",
                    title="后台任务已不存在",
                    detail=ORPHANED_RUN_MESSAGE,
                    source="runtime",
                ),
            )
            if not state.content.endswith(ORPHANED_RUN_MESSAGE):
                await _append_state_event(state, "delta", {"content": f"\n\n{ORPHANED_RUN_MESSAGE}"})
            await _append_state_event(
                state,
                "error",
                {"message": ORPHANED_RUN_MESSAGE, "reason": "hermes_run_not_found"},
            )
            ACTIVE_RUNS.pop(_active_key(profile, session_id), None)
            return {
                "stopped": True,
                "run_id": state.run_id,
                "detail": ORPHANED_RUN_MESSAGE,
                "hermes": {"error": "run_not_found"},
            }
        raise
    return {"stopped": True, "run_id": state.run_id, "hermes": result}
