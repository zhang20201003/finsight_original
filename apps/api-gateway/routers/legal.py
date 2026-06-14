from routers.agent_chat_router import AgentChatRouterConfig, create_agent_chat_router

LEGAL_SESSION_ID = "finsight-legal-session"
LEGAL_SESSION_PREFIX = "finsight-legal"


def _set_legal_session_id(session_id: str) -> None:
    global LEGAL_SESSION_ID
    LEGAL_SESSION_ID = session_id


_routes = create_agent_chat_router(
    AgentChatRouterConfig(
        prefix="/legal",
        tag="legal",
        profile="legal",
        initial_session_id=LEGAL_SESSION_ID,
        session_prefix=LEGAL_SESSION_PREFIX,
        endpoint_name_prefix="legal",
        on_session_id_change=_set_legal_session_id,
    )
)

router = _routes.router
legal_chat = _routes.chat
legal_chat_stream = _routes.chat_stream
legal_stop_chat = _routes.stop_chat
legal_active_chat = _routes.active_chat
legal_active_chat_stream = _routes.active_chat_stream
legal_chat_history = _routes.chat_history
legal_chat_sessions = _routes.chat_sessions
legal_create_session = _routes.create_session
legal_switch_session = _routes.switch_session
legal_reset_session = _routes.reset_session
