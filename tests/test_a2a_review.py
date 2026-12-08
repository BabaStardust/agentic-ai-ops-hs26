"""End-to-end A2A test (Hands-on 5) without network or GCP.

The critic A2A server (a2a_agents/critic/server.py) runs in-process; the engine's
RemoteA2aAgent talks to it through an httpx ASGI transport. Both sides use a fake
LLM, so the test checks the protocol path: agent card resolution, the message the
critic receives (it must contain the user request and the summary) and the
critique flowing back into the engine session.

Run: uv run pytest tests/test_a2a_review.py -p no:cacheprovider --no-cov
"""

from __future__ import annotations

import importlib.util
from collections.abc import AsyncGenerator
from pathlib import Path

import httpx
import pytest
from google.adk.a2a.agent import RemoteA2aAgent
from google.adk.agents import LlmAgent
from google.adk.apps.app import App
from google.adk.artifacts import InMemoryArtifactService
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

import app.agent_repo.summarizer_reviewed.agent as reviewed_module

ROOT = Path(__file__).resolve().parents[1]


def _load_critic_server():
    spec = importlib.util.spec_from_file_location("critic_server", ROOT / "a2a_agents/critic/server.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeLlm(BaseLlm):
    critic_inputs: list[str] = []

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        system = str(llm_request.config.system_instruction or "")
        if "reviewer of summaries" in system:
            self.critic_inputs.append(
                "\n".join(p.text for c in llm_request.contents for p in c.parts or [] if p.text)
            )
            text = "**Review** – overall score 4/5"
        else:
            text = "TL;DR: A2A connects agents across system boundaries."
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text=text)]))


@pytest.mark.asyncio
async def test_summary_is_reviewed_by_external_a2a_agent(monkeypatch):
    fake = FakeLlm(model="gemini-fake", critic_inputs=[])
    monkeypatch.setattr(LlmAgent, "canonical_model", property(lambda self: fake))

    critic_app = _load_critic_server().app
    async with critic_app.router.lifespan_context(critic_app):
        client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=critic_app), base_url="http://localhost:8001"
        )
        remote = RemoteA2aAgent(
            name="summary_critic",
            agent_card="http://localhost:8001/.well-known/agent-card.json",
            httpx_client=client,
        )
        pipeline = reviewed_module.build_pipeline(remote)

        sessions = InMemorySessionService()
        app = App(name="summarizer_reviewed_app", root_agent=pipeline)
        runner = Runner(app=app, session_service=sessions, artifact_service=InMemoryArtifactService())
        session = await sessions.create_session(app_name=app.name, user_id="u")

        texts, authors = [], []
        async for event in runner.run_async(
            user_id="u",
            session_id=session.id,
            new_message=types.Content(role="user", parts=[types.Part(text="Summarize: A2A is a protocol ...")]),
        ):
            if event.content and event.content.parts:
                for p in event.content.parts:
                    if p.text:
                        texts.append(p.text)
                        authors.append(event.author)
        await client.aclose()

    assert any("TL;DR" in t for t in texts)
    assert any("overall score 4/5" in t for t in texts), texts
    assert "summary_critic" in authors
    # The critic must see both the user's source text and the summary.
    assert fake.critic_inputs, "critic was never called"
    assert "A2A is a protocol" in fake.critic_inputs[0]
    assert "TL;DR" in fake.critic_inputs[0]
