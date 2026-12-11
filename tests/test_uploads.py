"""Offline tests for chat uploads as artifacts.

Uploaded binary files are saved by ADK's SaveFilesAsArtifactsPlugin. They must
keep their real file name and stay listed in a new session (the in-memory
session service starts fresh after every server restart).

Run: uv run pytest tests/test_uploads.py -p no:cacheprovider --no-cov
"""

from __future__ import annotations

from collections.abc import AsyncGenerator

import pytest
from fastapi.testclient import TestClient
from google.adk.agents import LlmAgent
from google.adk.artifacts import InMemoryArtifactService
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from app.handlers.agent_team_app import create_agent_app
from app.handlers.agent_team_handler import AgentTeamHandler, upload_artifact_name

PDF = b"%PDF-1.4 fake"


class EchoLlm(BaseLlm):
    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text="ok")]))


def test_upload_artifact_name():
    assert upload_artifact_name("Prüfung.pdf") == "user:Prüfung.pdf"
    assert upload_artifact_name("../../etc/x.pdf") == "user:x.pdf"
    assert upload_artifact_name("C:\\Users\\me\\a.pdf") == "user:a.pdf"
    assert upload_artifact_name("") == "user:file"


@pytest.mark.asyncio
async def test_uploaded_pdf_survives_new_session():
    agent = LlmAgent(name="upload_agent", model=EchoLlm(model="fake"), instruction="Reply ok.")
    app = create_agent_app(agent)
    artifacts = InMemoryArtifactService()

    # Session 1: upload a PDF through the same message builder the WebSocket uses.
    sessions = InMemorySessionService()
    runner = Runner(app=app, session_service=sessions, artifact_service=artifacts)
    s1 = await sessions.create_session(app_name=app.name, user_id="u")
    message = AgentTeamHandler._build_user_content(
        "Fasse zusammen", files=[{"name": "Prüfung.pdf", "mime": "application/pdf", "data": PDF}]
    )
    async for _ in runner.run_async(user_id="u", session_id=s1.id, new_message=message):
        pass

    # "Server restart": a new, empty session service and a new session.
    sessions = InMemorySessionService()
    s2 = await sessions.create_session(app_name=app.name, user_id="u")
    keys = await artifacts.list_artifact_keys(app_name=app.name, user_id="u", session_id=s2.id)
    assert keys == ["user:Prüfung.pdf"]
    part = await artifacts.load_artifact(
        app_name=app.name, user_id="u", session_id=s2.id, filename="user:Prüfung.pdf"
    )
    assert part.inline_data.data == PDF


def test_download_header_handles_umlauts(monkeypatch):
    from agentic_ai_main import app as fastapi_app
    from app.api.v1 import agent_router as router_module

    class FakeService:
        async def load_artifact(self, **kwargs):
            return types.Part(inline_data=types.Blob(mime_type="application/pdf", data=PDF))

    monkeypatch.setattr(router_module.session_handler, "_agent_session_mapping", {"a": "s"})
    monkeypatch.setattr(type(router_module.artifact_service_handler), "service", property(lambda self: FakeService()))

    resp = TestClient(fastapi_app).get(
        "/api/v1/artifacts/download", params={"agent_id": "a", "filename": "user:Prüfung.pdf"}
    )
    assert resp.status_code == 200
    assert resp.content == PDF
    disposition = resp.headers["content-disposition"]
    assert "filename*=UTF-8''Pr%C3%BCfung.pdf" in disposition
    assert "user:" not in disposition
