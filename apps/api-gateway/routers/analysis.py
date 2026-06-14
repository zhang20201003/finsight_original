from routers.agent_chat_router import AgentChatRouterConfig, create_agent_chat_router

ANALYSIS_SESSION_ID = "finsight-analysis-session"
ANALYSIS_SESSION_PREFIX = "finsight-analysis"


def _set_analysis_session_id(session_id: str) -> None:
    global ANALYSIS_SESSION_ID
    ANALYSIS_SESSION_ID = session_id


_routes = create_agent_chat_router(
    AgentChatRouterConfig(
        prefix="/analysis",
        tag="analysis",
        profile="analysis",
        initial_session_id=ANALYSIS_SESSION_ID,
        session_prefix=ANALYSIS_SESSION_PREFIX,
        endpoint_name_prefix="analysis",
        on_session_id_change=_set_analysis_session_id,
    )
)

router = _routes.router
analysis_chat = _routes.chat
analysis_chat_stream = _routes.chat_stream
analysis_stop_chat = _routes.stop_chat
analysis_active_chat = _routes.active_chat
analysis_active_chat_stream = _routes.active_chat_stream
analysis_chat_history = _routes.chat_history
analysis_chat_sessions = _routes.chat_sessions
analysis_create_session = _routes.create_session
analysis_switch_session = _routes.switch_session
analysis_reset_session = _routes.reset_session
