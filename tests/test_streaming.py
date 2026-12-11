"""Streaming: SSE chunks are shown as the text so far, one agent at a time."""

from types import SimpleNamespace

import pytest
from google.adk.agents.run_config import StreamingMode
from google.adk.events import Event
from google.genai import types

from app.handlers.agent_team_handler import AgentTeamHandler, TurnTarget


def _event(author, text, partial=False, thought=False):
    return Event(
        author=author,
        partial=partial,
        content=types.Content(role="model", parts=[types.Part(text=text, thought=thought or None)]),
    )


class FakeRunner:
    def __init__(self, events):
        self.events, self.run_config = events, None

    async def run_async(self, *, run_config=None, **_):
        self.run_config = run_config
        for event in self.events:
            yield event


async def _stream(events):
    runner = FakeRunner(events)
    handler = AgentTeamHandler(SimpleNamespace(service=None))
    target = TurnTarget(agent_id="a", session_id="s", runner=runner)
    handler._log_session = lambda *_: _noop()
    out = [e async for e in handler.stream_agent_response("hi", target=target)]
    return out, runner


async def _noop():
    return None


@pytest.mark.asyncio
async def test_chunks_are_accumulated_and_sse_is_on():
    out, runner = await _stream([
        _event("a", "thinking…", partial=True, thought=True),
        _event("a", "Hal", partial=True),
        _event("a", "lo Welt", partial=True),
        _event("a", "Hallo Welt"),
    ])
    assert runner.run_config.streaming_mode == StreamingMode.SSE
    assert [(e["type"], e["content"]) for e in out] == [
        ("partial", "Hal"), ("partial", "Hallo Welt"), ("final", "Hallo Welt"),
    ]


@pytest.mark.asyncio
async def test_parallel_agents_stream_one_at_a_time():
    out, _ = await _stream([
        _event("web", "W1", partial=True),
        _event("paper", "P1", partial=True),   # held back: "web" is live
        _event("web", "W2", partial=True),
        _event("web", "W1W2", partial=False),
        _event("paper", "P2", partial=True),   # now "paper" goes live with all its text
    ])
    shown = [(e["author"], e["content"]) for e in out if e["type"] == "partial"]
    assert shown == [("web", "W1"), ("web", "W1W2"), ("paper", "P1P2")]
