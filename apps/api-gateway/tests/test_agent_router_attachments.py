import inspect
import sys
from pathlib import Path

import anyio

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from routers import agent_chat_router
from routers import analysis, factchecker, legal, tracking_agent
from schemas import ChatAttachment, ChatRequest


ROUTERS = [
    (analysis, analysis.analysis_chat, "analysis"),
    (factchecker, factchecker.factchecker_chat, "factchecker"),
    (tracking_agent, tracking_agent.tracking_agent_chat, "tracking"),
    (legal, legal.legal_chat, "legal"),
]


def _sample_request() -> ChatRequest:
    return ChatRequest(
        message="请分析附件",
        display_message="请分析这个文件",
        attachments=[
            ChatAttachment(
                id="att-1",
                filename="sample.md",
                content_type="text/markdown",
                size=12,
                path="/home/maoyd/finsight/backend/data/chat_uploads/sample.md",
                url="/api/chat/attachments/sample.md",
                kind="document",
            )
        ],
    )


def test_specialized_agent_chat_routes_forward_attachments(monkeypatch):
    async def run_case(module, handler, expected_profile):
        captured = {}

        async def fake_collect_chat_reply(message, async_session, **kwargs):
            captured["message"] = message
            captured["async_session"] = async_session
            captured.update(kwargs)
            return "ok"

        monkeypatch.setattr(agent_chat_router, "maybe_handle_model_control", lambda message, profile: None)
        monkeypatch.setattr(agent_chat_router, "collect_chat_reply", fake_collect_chat_reply)

        session = object()
        response = await handler(_sample_request(), async_session=session)

        assert response.reply == "ok"
        assert captured["message"] == "请分析附件"
        assert captured["async_session"] is session
        assert captured["profile"] == expected_profile
        assert captured["display_message"] == "请分析这个文件"
        assert len(captured["attachments"]) == 1
        assert captured["attachments"][0].filename == "sample.md"

    for module, handler, expected_profile in ROUTERS:
        anyio.run(run_case, module, handler, expected_profile)


def test_specialized_agent_stream_routes_forward_attachments_in_source():
    source = inspect.getsource(agent_chat_router.create_agent_chat_router)
    assert source.count("attachments=req.attachments") == 2


def test_agent_router_session_id_callback_runs_for_created_session():
    session_updates = []
    bundle = agent_chat_router.create_agent_chat_router(
        agent_chat_router.AgentChatRouterConfig(
            prefix="/demo",
            tag="demo",
            profile="analysis",
            initial_session_id="finsight-demo-session",
            session_prefix="finsight-demo",
            endpoint_name_prefix="demo",
            on_session_id_change=session_updates.append,
        )
    )

    created = anyio.run(bundle.create_session)

    assert created["created"] is True
    assert created["session_id"].startswith("finsight-demo-")
    assert session_updates == [created["session_id"]]
