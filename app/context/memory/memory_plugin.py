"""Memory Bank for every agent – one ADK plugin instead of per-agent wiring (Hands-on 7).

Registered in ``create_agent_app`` for all agents, including graph workflows
whose nodes are not LlmAgents with tools of their own:

- **Read:** once per turn the plugin searches the Memory Bank with the user's
  message (like ADK's ``preload_memory``) and adds the hits to every model
  request of that turn, so each node of a workflow sees them too.
- **Write:** after the turn it sends the session to the Memory Bank, which
  extracts facts (who the user is, preferences, explicit instructions) in the
  background. Generation takes a few seconds and only keeps facts worth
  remembering, so a plain summary request may add nothing.

All agents share one memory scope (see ``SharedScopeMemoryService``), so a fact
told to one agent is known to all of them.
"""

from __future__ import annotations

import structlog
from google.adk.agents.callback_context import CallbackContext
from google.adk.agents.invocation_context import InvocationContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.plugins.base_plugin import BasePlugin
from google.adk.utils.content_utils import extract_text_from_content
from google.genai import types

logger = structlog.get_logger(__name__)

MEMORY_CONTEXT_TEMPLATE = """\
The following facts are from your previous conversations with the user (shared
by all agents of this team). Use them when they help, e.g. to personalise the
answer, but do not mention the memory itself.
<PAST_CONVERSATIONS>
{facts}
</PAST_CONVERSATIONS>
"""


class MemoryPlugin(BasePlugin):
    """Preloads memories into every model call and saves each turn to memory."""

    def __init__(self) -> None:
        super().__init__(name="memory_plugin")
        # invocation_id -> memory context text ("" = searched, nothing found)
        self._context: dict[str, str] = {}

    async def _load(self, ctx: InvocationContext) -> str:
        query = extract_text_from_content(ctx.user_content, splitter=" ")
        if not query:
            return ""
        try:
            response = await ctx.memory_service.search_memory(
                app_name=ctx.app_name, user_id=ctx.user_id, query=query
            )
        except Exception:
            logger.warning("Memory search failed", exc_info=True)
            return ""
        facts = [
            extract_text_from_content(m.content, splitter=" ")
            for m in response.memories or []
        ]
        facts = [f"- {f}" for f in facts if f]
        logger.info("Memory preloaded", app_name=ctx.app_name, facts=len(facts))
        return MEMORY_CONTEXT_TEMPLATE.format(facts="\n".join(facts)) if facts else ""

    async def before_model_callback(
        self, *, callback_context: CallbackContext, llm_request: LlmRequest
    ) -> LlmResponse | None:
        ctx = callback_context.get_invocation_context()
        if ctx.memory_service is None:
            return None
        if ctx.invocation_id not in self._context:
            self._context[ctx.invocation_id] = await self._load(ctx)
        if text := self._context[ctx.invocation_id]:
            llm_request._insert_transient_user_content(  # same mechanism as preload_memory
                [types.Content(role="user", parts=[types.Part.from_text(text=text)])]
            )
        return None

    async def after_run_callback(self, *, invocation_context: InvocationContext) -> None:
        self._context.pop(invocation_context.invocation_id, None)
        if invocation_context.memory_service is None:
            return
        try:
            await invocation_context.memory_service.add_session_to_memory(invocation_context.session)
            logger.info(
                "Session sent to memory",
                app_name=invocation_context.app_name,
                events=len(invocation_context.session.events),
            )
        except Exception:
            logger.warning("Failed to add session to memory", exc_info=True)
