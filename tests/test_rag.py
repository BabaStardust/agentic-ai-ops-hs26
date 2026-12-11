"""Offline tests for the RAG Engine integration (Hands-on 9, RAG variant).

The RAG Engine call is replaced by a fake retrieve(), so the tool, the document
agent and the region handling are tested without GCP credentials.

Run: uv run pytest tests/test_rag.py -p no:cacheprovider --no-cov
"""

from __future__ import annotations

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

from app import config
from app.agent_repo.rag_agent import rag_agent
from app.context.rag import rag_engine_handler as handler_module
from app.context.rag.rag_engine_handler import rag_engine_handler
from app.context.rag.rag_tools import search_documents

CHUNKS = [{"source": "zuerich.pdf", "text": "Zürich hat 443'000 Einwohner.", "score": 0.91}]


@pytest.fixture
def fake_retrieve(monkeypatch):
    queries = []

    async def retrieve(query, top_k=5):
        queries.append((query, top_k))
        return CHUNKS

    monkeypatch.setattr(rag_engine_handler, "retrieve", retrieve)
    return queries


def test_corpus_location_comes_from_corpus_name(monkeypatch):
    monkeypatch.setattr(
        config, "RAG_CORPUS", "projects/p/locations/europe-west6/ragCorpora/6917529027641081856"
    )
    assert handler_module.corpus_location() == "europe-west6"
    monkeypatch.setattr(config, "RAG_CORPUS", "")
    assert handler_module.corpus_location() == config.GOOGLE_CLOUD_LOCATION


@pytest.mark.asyncio
async def test_search_documents(fake_retrieve):
    assert await search_documents("Einwohner Zürich", top_k=50) == {"results": CHUNKS}
    assert fake_retrieve == [("Einwohner Zürich", 10)]  # top_k is capped


@pytest.mark.asyncio
async def test_search_documents_reports_errors_and_empty_corpus(monkeypatch):
    async def empty(query, top_k=5):
        return []

    monkeypatch.setattr(rag_engine_handler, "retrieve", empty)
    assert (await search_documents("x"))["results"] == []

    async def broken(query, top_k=5):
        raise RuntimeError("RAG corpus not available")

    monkeypatch.setattr(rag_engine_handler, "retrieve", broken)
    assert "not available" in (await search_documents("x"))["error"]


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


@pytest.mark.asyncio
async def test_rag_agent_answers_from_retrieved_chunks(monkeypatch, fake_retrieve):
    fake = ScriptedLlm(
        model="gemini-fake",
        requests=[],
        script=[
            {"name": "search_documents", "args": {"query": "Einwohner Zürich"}},
            "Zürich hat rund 443'000 Einwohner. (Quellen: zuerich.pdf)",
        ],
    )
    monkeypatch.setattr(LlmAgent, "canonical_model", property(lambda self: fake))
    sessions = InMemorySessionService()
    app = App(name="rag_agent_app", root_agent=rag_agent)
    runner = Runner(app=app, session_service=sessions)
    session = await sessions.create_session(app_name=app.name, user_id="u")

    texts = []
    async for event in runner.run_async(
        user_id="u",
        session_id=session.id,
        new_message=types.Content(role="user", parts=[types.Part(text="Wie viele Einwohner hat Zürich?")]),
    ):
        if event.content and event.content.parts:
            texts.extend(p.text for p in event.content.parts if p.text)

    assert "zuerich.pdf" in texts[-1]
    assert fake_retrieve == [("Einwohner Zürich", 5)]
    # The retrieved chunk is fed back to the model as function response.
    responses = [
        p.function_response.response
        for c in fake.requests[-1].contents for p in c.parts or [] if p.function_response
    ]
    assert responses == [{"results": CHUNKS}]
