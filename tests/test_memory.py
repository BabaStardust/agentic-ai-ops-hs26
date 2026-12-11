"""Offline tests for the Memory Bank connection of all agents (Hands-on 7).

A recording fake replaces the Vertex Memory Bank. Checks that MemoryPlugin
preloads memories into every model call of a turn (one search per turn), saves
the session after each turn, and that all agents share one memory scope.

Run: uv run pytest tests/test_memory.py -p no:cacheprovider --no-cov
"""

from __future__ import annotations

from collections.abc import AsyncGenerator

import pytest
from google.adk.agents import LlmAgent
from google.adk.memory import BaseMemoryService
from google.adk.memory.base_memory_service import SearchMemoryResponse
from google.adk.memory.memory_entry import MemoryEntry
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService, Session
from google.genai import types

from app.agent_repo.agent_registry import list_agents
from app.context.memory.memory_bank_handler import SharedScopeMemoryService
from app.handlers.agent_team_app import create_agent_app

FACT = "The user's name is Nicola and they prefer answers in German."


class RecordingMemory(BaseMemoryService):
    def __init__(self) -> None:
        self.searches: list[tuple[str, str]] = []
        self.saved: list[Session] = []

    async def add_session_to_memory(self, session: Session) -> None:
        self.saved.append(session)

    async def search_memory(self, *, app_name: str, user_id: str, query: str) -> SearchMemoryResponse:
        self.searches.append((app_name, query))
        fact = MemoryEntry(content=types.Content(parts=[types.Part(text=FACT)]))
        return SearchMemoryResponse(memories=[fact])


def get_time() -> dict:
    """Return the current time."""
    return {"time": "12:00"}


class ScriptedLlm(BaseLlm):
    script: list = []
    requests: list[LlmRequest] = []

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        self.requests.append(llm_request)
        step = self.script.pop(0)
        if isinstance(step, dict):
            part = types.Part(function_call=types.FunctionCall(name=step["name"], args=step["args"]))
        else:
            part = types.Part(text=step)
        yield LlmResponse(content=types.Content(role="model", parts=[part]))


def _request_text(request: LlmRequest) -> str:
    return " ".join(p.text or "" for c in request.contents for p in c.parts or [])


@pytest.mark.asyncio
async def test_memory_plugin_preloads_once_and_saves_each_turn():
    llm = ScriptedLlm(
        model="fake",
        requests=[],
        script=[{"name": "get_time", "args": {}}, "Es ist 12 Uhr.", "Gern geschehen."],
    )
    agent = LlmAgent(name="any_agent", model=llm, instruction="Help.", tools=[get_time])
    app = create_agent_app(agent)
    memory = SharedScopeMemoryService(RecordingMemory(), app_name="agentic_team")
    sessions = InMemorySessionService()
    runner = Runner(app=app, session_service=sessions, memory_service=memory)
    session = await sessions.create_session(app_name=app.name, user_id="u")

    async def turn(text: str) -> None:
        msg = types.Content(role="user", parts=[types.Part(text=text)])
        async for _ in runner.run_async(user_id="u", session_id=session.id, new_message=msg):
            pass

    await turn("Wie spät ist es?")  # two model calls: tool call + answer
    assert len(llm.requests) == 2
    assert all(FACT in _request_text(r) for r in llm.requests)
    # One search per turn, in the shared scope; the session is saved after the turn.
    assert memory.inner.searches == [("agentic_team", "Wie spät ist es?")]
    assert len(memory.inner.saved) == 1
    assert memory.inner.saved[0].app_name == "agentic_team"
    assert memory.inner.saved[0].id == session.id

    await turn("Danke")
    assert len(memory.inner.searches) == 2 and len(memory.inner.saved) == 2


@pytest.mark.asyncio
async def test_agents_run_without_memory_service():
    llm = ScriptedLlm(model="fake", requests=[], script=["ok"])
    app = create_agent_app(LlmAgent(name="plain", model=llm, instruction="Help."))
    sessions = InMemorySessionService()
    runner = Runner(app=app, session_service=sessions)  # no memory_service
    session = await sessions.create_session(app_name=app.name, user_id="u")
    msg = types.Content(role="user", parts=[types.Part(text="hi")])
    async for _ in runner.run_async(user_id="u", session_id=session.id, new_message=msg):
        pass
    assert "PAST_CONVERSATIONS" not in _request_text(llm.requests[0])


def test_every_agent_has_memory():
    assert all(a.get("has_memory") for a in list_agents())
