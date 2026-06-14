from routers.agent_chat_router import AgentChatRouterConfig, create_agent_chat_router

FACTCHECKER_SESSION_ID = "finsight-factchecker-session"
FACTCHECKER_SESSION_PREFIX = "finsight-factchecker"


def _set_factchecker_session_id(session_id: str) -> None:
    global FACTCHECKER_SESSION_ID
    FACTCHECKER_SESSION_ID = session_id


_routes = create_agent_chat_router(
    AgentChatRouterConfig(
        prefix="/factchecker",
        tag="factchecker",
        profile="factchecker",
        initial_session_id=FACTCHECKER_SESSION_ID,
        session_prefix=FACTCHECKER_SESSION_PREFIX,
        endpoint_name_prefix="factchecker",
        on_session_id_change=_set_factchecker_session_id,
    )
)

router = _routes.router
factchecker_chat = _routes.chat
factchecker_chat_stream = _routes.chat_stream
factchecker_stop_chat = _routes.stop_chat
factchecker_active_chat = _routes.active_chat
factchecker_active_chat_stream = _routes.active_chat_stream
factchecker_chat_history = _routes.chat_history
factchecker_chat_sessions = _routes.chat_sessions
factchecker_create_session = _routes.create_session
factchecker_switch_session = _routes.switch_session
factchecker_reset_session = _routes.reset_session
