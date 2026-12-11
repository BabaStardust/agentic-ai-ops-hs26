"""Memory bank handler – wraps ADK VertexAiMemoryBankService for the application.

The Memory Bank scopes memories by ``{app_name, user_id}``. Every agent runs in
its own ADK App (``<agent_id>_app``), so without a shared scope each agent would
only remember its own conversations. ``SharedScopeMemoryService`` maps all apps
to ``config.MEMORY_SCOPE``: one memory per user, shared by all agents.
"""

from __future__ import annotations

from typing import Any

import structlog

from google.adk.memory import BaseMemoryService, VertexAiMemoryBankService
from google.adk.memory.base_memory_service import SearchMemoryResponse
from google.adk.sessions import Session

from app import config
from app.context.agent_engine import get_agent_engine_id

logger = structlog.get_logger(__name__)


class SharedScopeMemoryService(BaseMemoryService):
    """Delegates to another memory service, with one ``app_name`` for all agents."""

    def __init__(self, inner: BaseMemoryService, app_name: str) -> None:
        self.inner = inner
        self.app_name = app_name

    async def add_session_to_memory(self, session: Session) -> None:
        await self.inner.add_session_to_memory(session.model_copy(update={"app_name": self.app_name}))

    async def add_events_to_memory(self, **kwargs: Any) -> None:
        await self.inner.add_events_to_memory(**{**kwargs, "app_name": self.app_name})

    async def add_memory(self, **kwargs: Any) -> None:
        await self.inner.add_memory(**{**kwargs, "app_name": self.app_name})

    async def search_memory(self, *, app_name: str, user_id: str, query: str) -> SearchMemoryResponse:
        return await self.inner.search_memory(app_name=self.app_name, user_id=user_id, query=query)


class MemoryBankHandler:
    """Provides a configured Agent Platform Memory Bank service.

    Initialisation is best-effort: if the Agent Runtime cannot be
    created (e.g. region not supported), the handler logs a warning
    and ``service`` returns ``None``.
    """

    def __init__(self) -> None:
        self._service: SharedScopeMemoryService | None = None
        try:
            agent_engine_id = get_agent_engine_id()
            self._service = SharedScopeMemoryService(
                VertexAiMemoryBankService(
                    project=config.GOOGLE_CLOUD_PROJECT,
                    location=config.MEMORY_BANK_LOCATION,
                    agent_engine_id=agent_engine_id,
                ),
                app_name=config.MEMORY_SCOPE,
            )
            logger.info(
                "Memory bank service initialized",
                project=config.GOOGLE_CLOUD_PROJECT,
                location=config.MEMORY_BANK_LOCATION,
                agent_engine_id=agent_engine_id,
                scope=config.MEMORY_SCOPE,
            )
        except Exception:
            logger.warning(
                "Memory bank unavailable – running without memory",
                exc_info=True,
            )

    @property
    def service(self) -> SharedScopeMemoryService | None:
        """The underlying ADK memory bank service, or ``None`` if init failed."""
        return self._service


# ---------------------------------------------------------------------------
# Singleton – shared across all connections for the application lifetime.
# ---------------------------------------------------------------------------

memory_bank_handler = MemoryBankHandler()
