from routers.agent_chat_router import AgentChatRouterConfig, create_agent_chat_router

TRACKING_SESSION_ID = "finsight-tracking-session"
TRACKING_SESSION_PREFIX = "finsight-tracking"


def _set_tracking_session_id(session_id: str) -> None:
    global TRACKING_SESSION_ID
    TRACKING_SESSION_ID = session_id


_routes = create_agent_chat_router(
    AgentChatRouterConfig(
        prefix="/tracking",
        tag="tracking_agent",
        profile="tracking",
        initial_session_id=TRACKING_SESSION_ID,
        session_prefix=TRACKING_SESSION_PREFIX,
        endpoint_name_prefix="tracking_agent",
        on_session_id_change=_set_tracking_session_id,
    )
)

router = _routes.router
tracking_agent_chat = _routes.chat
tracking_agent_chat_stream = _routes.chat_stream
tracking_agent_stop_chat = _routes.stop_chat
tracking_agent_active_chat = _routes.active_chat
tracking_agent_active_chat_stream = _routes.active_chat_stream
tracking_agent_chat_history = _routes.chat_history
tracking_agent_chat_sessions = _routes.chat_sessions
tracking_agent_create_session = _routes.create_session
tracking_agent_switch_session = _routes.switch_session
tracking_agent_reset_session = _routes.reset_session
