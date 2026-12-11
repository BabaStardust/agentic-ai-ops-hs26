"""Offline tests for the research team workflow (Hands-on 4, OKF and RAG branches from Hands-on 9).

A fake LLM replaces Gemini, so routing, parallel branches, the JoinNode and the
review cycle can be tested without GCP credentials. The arXiv MCP server is not
running here, which also checks that the team survives an unreachable MCP server.

Run: uv run pytest tests/test_research_team.py -p no:cacheprovider --no-cov
"""

from __future__ import annotations

import json
from collections.abc import AsyncGenerator

import pytest
from google.adk.agents import LlmAgent
from google.adk.apps.app import App
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from app.agent_repo.research_team import research_team


class FakeLlm(BaseLlm):
    """Answers based on which agent's instruction is in the request."""

    route: str = "research"
    reject_first_review: bool = True
    calls: list[str] = []

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        system = str(llm_request.config.system_instruction or "")
        if "You triage" in system:
            name, text = "triage", json.dumps({"route": self.route, "topic": "What is A2A?"})
        elif "Answer the question briefly" in system:
            name, text = "direct_answer", "Direct answer."
        elif "Research the question on the web" in system:
            name, text = "web_researcher", "- A2A is an agent protocol (https://a2a-protocol.org)"
        elif "Find the 3-5" in system:
            name, text = "paper_researcher", "- Paper X (2025)"
        elif "document corpus (RAG Engine)" in system:
            name, text = "rag_researcher", "- Zurich runs an A2A pilot (RAG: zuerich.pdf)"
        elif "internal knowledge base (OKF)" in system:
            name = "knowledge_researcher"
            results = [
                p.function_response.response
                for c in llm_request.contents for p in c.parts or [] if p.function_response
            ]
            if not results:
                # First turn: call the real OKF tool.
                self.calls.append(name)
                call = types.FunctionCall(name="search_concepts", args={"query": "A2A agent protocol"})
                yield LlmResponse(content=types.Content(role="model", parts=[types.Part(function_call=call)]))
                return
            top = results[0]["results"][0]["id"]
            text = f"- A2A connects agents across frameworks (OKF: {top})"
        elif "Write a research briefing" in system:
            name = "writer"
            text = f"Draft {self.calls.count('writer') + 1}"
        elif "Review the briefing" in system:
            name = "reviewer"
            approved = not (self.reject_first_review and "reviewer" not in self.calls)
            text = json.dumps({"approved": approved, "feedback": "" if approved else "Add sources."})
        else:
            raise AssertionError(f"Unexpected request: {system[:80]}")
        self.calls.append(name)
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text=text)]))


async def _run(fake: FakeLlm, monkeypatch) -> tuple[list[str], dict]:
    monkeypatch.setattr(LlmAgent, "canonical_model", property(lambda self: fake))
    sessions = InMemorySessionService()
    app = App(name="research_team_test", root_agent=research_team)
    runner = Runner(app=app, session_service=sessions)
    session = await sessions.create_session(app_name=app.name, user_id="u")
    texts = []
    async for event in runner.run_async(
        user_id="u",
        session_id=session.id,
        new_message=types.Content(role="user", parts=[types.Part(text="Explain A2A")]),
    ):
        if event.content and event.content.parts:
            texts.extend(p.text for p in event.content.parts if p.text)
    session = await sessions.get_session(app_name=app.name, user_id="u", session_id=session.id)
    return texts, session.state


@pytest.mark.asyncio
async def test_research_path_with_one_revision(monkeypatch):
    fake = FakeLlm(model="gemini-fake", route="research", calls=[])
    texts, state = await _run(fake, monkeypatch)

    assert fake.calls[0] == "triage"
    assert {"web_researcher", "paper_researcher", "knowledge_researcher", "rag_researcher"} <= set(fake.calls)
    assert fake.calls.count("writer") == 2  # rejected once -> one revision
    assert fake.calls.count("reviewer") == 2
    assert "direct_answer" not in fake.calls
    assert state["revisions"] == 1
    assert "Paper X" in state["research_notes"] and "a2a-protocol" in state["research_notes"]
    # The OKF branch used the real knowledge base: search_concepts found the a2a concept.
    assert "(OKF: a2a)" in state["research_notes"]
    assert "## Document corpus (RAG)" in state["research_notes"] and "(RAG: zuerich.pdf)" in state["research_notes"]
    assert any("Draft 2" in t and "Reviewed briefing" in t for t in texts)


@pytest.mark.asyncio
async def test_direct_path(monkeypatch):
    fake = FakeLlm(model="gemini-fake", route="direct", calls=[])
    texts, _ = await _run(fake, monkeypatch)

    assert fake.calls == ["triage", "direct_answer"]
    assert "Direct answer." in texts


@pytest.mark.asyncio
async def test_revision_cycle_is_bounded(monkeypatch):
    # Reviewer never approves -> the gate must stop after MAX_REVISIONS.
    class NeverApprove(FakeLlm):
        async def generate_content_async(self, llm_request, stream=False):
            if "Review the briefing" in str(llm_request.config.system_instruction):
                self.calls.append("reviewer")
                text = json.dumps({"approved": False, "feedback": "More."})
                yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text=text)]))
                return
            async for r in super().generate_content_async(llm_request, stream):
                yield r

    fake = NeverApprove(model="gemini-fake", route="research", calls=[])
    texts, state = await _run(fake, monkeypatch)
    assert fake.calls.count("writer") == 2
    assert state["revisions"] == 1
    assert any("Reviewed briefing" in t for t in texts)
