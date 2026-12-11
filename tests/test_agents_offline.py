"""Offline tests for the summarizer (Hands-on 1-3, 6-8) and the course tutor (Hands-on 9).

A scripted fake LLM issues real function calls, so the tools run for real
(state, artifacts, OKF) while no GCP credentials are needed. The arXiv MCP
server and the Memory Bank are not available here; the agents must still work.

Run: uv run pytest tests/test_agents_offline.py -p no:cacheprovider --no-cov
"""

from __future__ import annotations

from collections.abc import AsyncGenerator

import pytest
from google.adk.agents import LlmAgent
from google.adk.apps.app import App
from google.adk.artifacts import InMemoryArtifactService
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from app.agent_repo.agent_registry import list_agents
from app.agent_repo.course_tutor import course_tutor
from app.agent_repo.summarizer_agent import summarizer_agent


class ScriptedLlm(BaseLlm):
    """Returns the next scripted step per call: a function call (dict) or text (str)."""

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


async def _turn(runner: Runner, session_id: str, text: str) -> list[str]:
    out = []
    async for event in runner.run_async(
        user_id="u",
        session_id=session_id,
        new_message=types.Content(role="user", parts=[types.Part(text=text)]),
    ):
        if event.content and event.content.parts:
            out.extend(p.text for p in event.content.parts if p.text)
    return out


def test_registry_lists_all_agents():
    agents = {a["id"]: a for a in list_agents()}
    assert set(agents) == {
        "greeting_agent", "summarizer_agent", "research_team", "summarizer_reviewed", "course_tutor",
        "rag_agent", "youtube_agent",
    }
    assert agents["summarizer_agent"].get("has_artifacts") and agents["summarizer_agent"].get("has_memory")
    assert agents["rag_agent"].get("has_rag")


@pytest.mark.asyncio
async def test_summarizer_state_and_artifacts(monkeypatch):
    fake = ScriptedLlm(
        model="gemini-fake",
        requests=[],
        script=[
            # turn 1: store preference, save PDF, answer
            {"name": "set_summary_preferences", "args": {"length": "3 bullet points", "language": "German"}},
            {"name": "save_pdf_artifact", "args": {"filename": "a2a summary", "title": "A2A – Überblick", "content": "# Kern\n- Agenten sprechen über Systemgrenzen"}},
            "Zusammenfassung gespeichert als a2a_summary.pdf.",
            # turn 2: plain answer (preferences must now be in the instruction)
            "Zweite Zusammenfassung.",
        ],
    )
    monkeypatch.setattr(LlmAgent, "canonical_model", property(lambda self: fake))
    sessions, artifacts = InMemorySessionService(), InMemoryArtifactService()
    app = App(name="summarizer_agent_app", root_agent=summarizer_agent)
    runner = Runner(app=app, session_service=sessions, artifact_service=artifacts)
    session = await sessions.create_session(app_name=app.name, user_id="u")

    texts = await _turn(runner, session.id, "Fasse A2A zusammen, immer auf Deutsch in 3 Punkten, als PDF")
    assert "a2a_summary.pdf" in texts[-1]

    state = (await sessions.get_session(app_name=app.name, user_id="u", session_id=session.id)).state
    assert state["user:summary_preferences"] == {"length": "3 bullet points", "language": "German"}
    assert state["last_summary"].startswith("Zusammenfassung gespeichert")

    keys = await artifacts.list_artifact_keys(app_name=app.name, user_id="u", session_id=session.id)
    assert "a2a_summary.pdf" in keys
    pdf = await artifacts.load_artifact(app_name=app.name, user_id="u", session_id=session.id, filename="a2a_summary.pdf")
    assert pdf.inline_data.data.startswith(b"%PDF")

    await _turn(runner, session.id, "Und jetzt MCP?")
    instruction = str(fake.requests[-1].config.system_instruction)
    assert "3 bullet points" in instruction and "German" in instruction

    # All declared tools reach the model (built-ins as tools, functions as declarations).
    declared = {
        d.name for t in fake.requests[0].config.tools or [] for d in (t.function_declarations or [])
    }
    assert {"load_web_page", "set_summary_preferences", "save_pdf_artifact", "save_markdown_artifact", "load_artifacts"} <= declared
    assert any(t.google_search for t in fake.requests[0].config.tools)
    assert any(t.url_context for t in fake.requests[0].config.tools)


@pytest.mark.asyncio
async def test_course_tutor_progressive_loading(monkeypatch):
    fake = ScriptedLlm(
        model="gemini-fake",
        requests=[],
        script=[
            {"name": "search_concepts", "args": {"query": "long term memory"}},
            {"name": "read_concept", "args": {"concept_id": "memory-bank"}},
            "PreloadMemory lädt immer, LoadMemory bei Bedarf. (Source: Day 1, slides 105-114)",
        ],
    )
    monkeypatch.setattr(LlmAgent, "canonical_model", property(lambda self: fake))
    sessions = InMemorySessionService()
    app = App(name="course_tutor_app", root_agent=course_tutor)
    runner = Runner(app=app, session_service=sessions)
    session = await sessions.create_session(app_name=app.name, user_id="u")

    texts = await _turn(runner, session.id, "Was ist der Unterschied zwischen PreloadMemory und LoadMemory?")
    assert "slides 105-114" in texts[-1]

    # The function responses fed back to the model contain the real OKF results.
    last = fake.requests[-1]
    responses = [
        p.function_response.response
        for c in last.contents for p in c.parts or [] if p.function_response
    ]
    assert responses[0]["results"][0]["id"] == "memory-bank"
    assert "PreloadMemory" in responses[1]["content"]
