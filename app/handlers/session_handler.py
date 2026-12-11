"""Session handler – manages one persistent session per agent.

Sessions are keyed by ``agent_id``.  On Cloud Run the handler uses
``VertexAiSessionService`` so sessions survive restarts and scale-out.
Locally it falls back to ``InMemorySessionService`` when the Agent Platform
backend is unavailable.
"""

import structlog

from google.adk.sessions import InMemorySessionService, Session, VertexAiSessionService

from app import config
from app.context.agent_engine import get_agent_engine_id

logger = structlog.get_logger(__name__)

# Session-state keys used by the session switcher in the UI.
# All agents share one Agent Runtime on Vertex, so list_sessions() returns the
# sessions of every agent; the agent tag tells them apart.
SESSION_AGENT_KEY = "session_agent"
SESSION_TITLE_KEY = "session_title"

# Messages the UI sends on its own (greeting on connect / agent switch). They
# neither name a session nor show up in its history.
AUTO_PROMPTS = frozenset({"Hello!", "Hello! Please introduce yourself briefly."})


def _create_session_service() -> InMemorySessionService | VertexAiSessionService:
    """Create the session service based on ``SESSION_BACKEND`` config.

    - ``"vertex"`` → VertexAiSessionService (persistent, requires Agent Runtime)
    - ``"inmemory"`` → InMemorySessionService (fast, sessions lost on restart)
    """
    if config.SESSION_BACKEND != "VERTEX":
        logger.info("Using InMemorySessionService (SESSION_BACKEND=%s)", config.SESSION_BACKEND)
        return InMemorySessionService()

    try:
        agent_engine_id = get_agent_engine_id()
        svc = VertexAiSessionService(
            project=config.GOOGLE_CLOUD_PROJECT,
            location=config.MEMORY_BANK_LOCATION,
            agent_engine_id=agent_engine_id,
        )
        logger.info(
            "Using VertexAiSessionService",
            project=config.GOOGLE_CLOUD_PROJECT,
            location=config.MEMORY_BANK_LOCATION,
            agent_engine_id=agent_engine_id,
        )
        return svc
    except Exception:
        logger.warning(
            "VertexAiSessionService unavailable – falling back to InMemorySessionService",
            exc_info=True,
        )
        return InMemorySessionService()


class SessionHandler:
    """Owns the ADK session service and keeps one session alive per agent.

    A single instance of this class should be created at application startup
    and shared across all connections / handlers.
    """

    def __init__(self) -> None:
        self._service = _create_session_service()
        self._agent_session_mapping: dict[str, str] = {}  # agent_id -> session_id

    @property
    def service(self) -> InMemorySessionService | VertexAiSessionService:
        """The underlying ADK session service (required by ``Runner``)."""
        return self._service

    async def get_or_create_session(self, app_name: str, agent_id: str) -> Session:
        """Return the existing session for *agent_id*, or create a new one.

        If a session for *agent_id* already exists in memory it is returned
        unchanged, preserving the full conversation history.  A new session is
        only created the first time a particular agent is used.
        """
        if agent_id in self._agent_session_mapping:
            session = await self._service.get_session(
                app_name=app_name,
                user_id=config.USER_ID,
                session_id=self._agent_session_mapping[agent_id],
            )

            if session is not None:
                logger.debug(
                    "Reusing existing session",
                    agent_id=agent_id,
                    session_id=session.id,
                )
                return session

        session = await self._service.create_session(
            app_name=app_name,
            user_id=config.USER_ID,
            state={SESSION_AGENT_KEY: agent_id},
        )

        self._agent_session_mapping[agent_id] = session.id

        logger.info(
            "Created new session for agent",
            agent_id=agent_id,
            session_id=session.id,
        )

        return session

    async def reset_session(self, app_name: str, agent_id: str) -> Session:
        """Discard the current session for *agent_id* and create a fresh one."""
        self._agent_session_mapping.pop(agent_id, None)
        return await self.get_or_create_session(app_name, agent_id)

    def _belongs_to(self, session: Session, agent_id: str) -> bool:
        """True if *session* is one of *agent_id*'s sessions.

        Untagged sessions (created before the tag existed) are only accepted
        in memory, where sessions are already separated by app name.
        """
        tag = session.state.get(SESSION_AGENT_KEY)
        if tag is None:
            return isinstance(self._service, InMemorySessionService)
        return tag == agent_id

    async def list_agent_sessions(self, app_name: str, agent_id: str) -> list[dict]:
        """Sessions of *agent_id*, newest first, as ``{id, title, last_update_time}``."""
        response = await self._service.list_sessions(app_name=app_name, user_id=config.USER_ID)
        sessions = [s for s in response.sessions if self._belongs_to(s, agent_id)]
        sessions.sort(key=lambda s: s.last_update_time, reverse=True)
        return [
            {
                "id": s.id,
                "title": s.state.get(SESSION_TITLE_KEY, ""),
                "last_update_time": s.last_update_time,
            }
            for s in sessions
        ]

    async def get_agent_session(self, app_name: str, agent_id: str, session_id: str) -> Session | None:
        """Load *session_id* with its events if it belongs to *agent_id*, else None."""
        session = await self._service.get_session(
            app_name=app_name, user_id=config.USER_ID, session_id=session_id
        )
        if session is None or not self._belongs_to(session, agent_id):
            return None
        return session

    def activate(self, agent_id: str, session_id: str) -> None:
        """Make *session_id* the current session of *agent_id*."""
        self._agent_session_mapping[agent_id] = session_id


def session_history(session: Session) -> list[dict]:
    """Chat history of *session* as the UI shows it live.

    Per user turn the UI keeps one agent bubble and overwrites it with each
    new text, so only the last agent text of a turn is returned. Thoughts and
    the automatic greeting prompts are left out.
    """
    messages: list[dict] = []
    for event in session.events:
        if not event.content or not event.content.parts:
            continue
        text = "".join(p.text for p in event.content.parts if p.text and not p.thought)
        if not text or event.partial:
            continue
        if event.author == "user":
            if text.strip() in AUTO_PROMPTS:
                messages.append({"role": "auto"})
            else:
                messages.append({"role": "user", "content": text})
        elif messages and messages[-1]["role"] == "agent":
            messages[-1] = {"role": "agent", "author": event.author, "content": text}
        else:
            messages.append({"role": "agent", "author": event.author, "content": text})
    return [m for m in messages if m["role"] != "auto"]


# ---------------------------------------------------------------------------
# Singleton – single instance shared across all connections for the entire
# application lifetime, so agent sessions persist across WebSocket reconnections.
# ---------------------------------------------------------------------------

session_handler = SessionHandler()
