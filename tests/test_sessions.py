"""Session switcher: agent tag, listing, switching, title and history (offline)."""

import asyncio

from google.adk.events import Event
from google.adk.sessions import InMemorySessionService, Session
from google.genai.types import Content, Part

from app.handlers.agent_team_handler import AgentTeamHandler
from app.handlers.session_handler import (
    SESSION_AGENT_KEY,
    SESSION_TITLE_KEY,
    SessionHandler,
    session_history,
)


def _handler() -> SessionHandler:
    handler = SessionHandler.__new__(SessionHandler)
    handler._service = InMemorySessionService()
    handler._agent_session_mapping = {}
    return handler


def _event(author: str, text: str, thought: bool = False) -> Event:
    return Event(author=author, content=Content(role="user" if author == "user" else "model",
                                                 parts=[Part(text=text, thought=thought)]))


def test_new_sessions_are_tagged_and_listed_newest_first():
    async def run():
        sh = _handler()
        first = await sh.get_or_create_session("greeting_agent_app", "greeting_agent")
        second = await sh.reset_session("greeting_agent_app", "greeting_agent")
        assert first.state[SESSION_AGENT_KEY] == "greeting_agent"
        listed = await sh.list_agent_sessions("greeting_agent_app", "greeting_agent")
        assert [s["id"] for s in listed] == [second.id, first.id]
        assert sh._agent_session_mapping["greeting_agent"] == second.id

    asyncio.run(run())


def test_sessions_of_other_agents_are_rejected():
    async def run():
        sh = _handler()
        other = await sh._service.create_session(
            app_name="greeting_agent_app", user_id="user", state={SESSION_AGENT_KEY: "summarizer_agent"}
        )
        assert await sh.get_agent_session("greeting_agent_app", "greeting_agent", other.id) is None
        assert await sh.list_agent_sessions("greeting_agent_app", "greeting_agent") == []

    asyncio.run(run())


def test_switch_session_activates_it_and_returns_history():
    async def run():
        sh = _handler()
        handler = AgentTeamHandler(sh)
        await handler.create_agent_team_runner("greeting_agent")
        old_id = handler.session_id
        await handler.create_new_session()
        assert handler.session_id != old_id

        history = await handler.switch_session(old_id)
        assert handler.session_id == old_id
        assert sh._agent_session_mapping["greeting_agent"] == old_id
        assert history == []

    asyncio.run(run())


def test_title_comes_from_first_real_prompt_only():
    handler = AgentTeamHandler(_handler())
    handler._needs_title = True
    assert handler._title_delta("Hello!", None) is None
    assert handler._title_delta("Was ist   A2A?", None) == {SESSION_TITLE_KEY: "Was ist A2A?"}
    assert handler._title_delta("Zweite Frage", None) is None


def test_history_keeps_last_agent_text_per_turn_and_drops_auto_prompts():
    session = Session(id="s", app_name="a", user_id="u", events=[
        _event("user", "Hello!"),
        _event("greeting_agent", "Hi, I am the tutor."),
        _event("user", "Was ist MCP?"),
        _event("triage", '{"route": "research"}'),
        _event("writer", "thinking…", thought=True),
        _event("writer", "MCP verbindet Tools."),
    ])
    assert session_history(session) == [
        {"role": "agent", "author": "greeting_agent", "content": "Hi, I am the tutor."},
        {"role": "user", "content": "Was ist MCP?"},
        {"role": "agent", "author": "writer", "content": "MCP verbindet Tools."},
    ]
