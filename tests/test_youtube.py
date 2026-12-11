"""Offline tests for the YouTube Research Agent.

Metadata lookup, Gemini analysis and RAG Engine are replaced by fakes, so URL
recognition, the deterministic estimate, the immediate confirmation, the RAG
entry and the chat route are tested without network or GCP.

Run: uv run pytest tests/test_youtube.py -p no:cacheprovider --no-cov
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

from app.agent_repo.youtube_agent import agent as yt_agent
from app.agent_repo.youtube_agent import youtube_agent
from app.context.rag.rag_engine_handler import rag_engine_handler
from app.context.youtube.youtube_tools import (
    VideoInfo,
    estimate_seconds,
    extract_video_id,
    format_duration,
    format_estimate,
    rag_document,
)

VID = "dQw4w9WgXcQ"
INFO = VideoInfo(
    video_id=VID, url=f"https://www.youtube.com/watch?v={VID}", title="Agent Talk",
    channel="FHNW", duration_s=213, duration_source="page",
)
SUMMARY = "## TL;DR\nAgents brauchen Tools.\n## Kernaussagen\n- 00:10 Tools"


@pytest.mark.parametrize("text", [
    f"https://www.youtube.com/watch?v={VID}",
    f"schau dir das an: https://youtube.com/watch?feature=share&v={VID}&t=42 danke",
    f"https://youtu.be/{VID}?si=abc",
    f"https://www.youtube.com/shorts/{VID}",
    f"https://m.youtube.com/live/{VID}",
    f"youtube.com/embed/{VID}",
])
def test_extract_video_id(text):
    assert extract_video_id(text) == VID


@pytest.mark.parametrize("text", [
    "Worum ging es im letzten Video?",
    "https://example.com/watch?v=dQw4w9WgXcQ",
    "https://www.youtube.com/watch?v=tooShort",
    "https://www.youtube.com/channel/UC1234567890",
])
def test_no_video_id(text):
    assert extract_video_id(text) is None


def test_estimate_is_deterministic_and_grows_with_length():
    assert estimate_seconds(213) == estimate_seconds(213)
    assert estimate_seconds(60) < estimate_seconds(600) < estimate_seconds(3600)
    assert estimate_seconds(None) == estimate_seconds(600)  # unknown length = 10 min
    assert all(estimate_seconds(d) % 15 == 0 for d in (0, 19, 213, 3599))
    assert format_estimate(45) == "ca. 45 Sekunden"
    assert format_estimate(150) == "ca. 3 Minuten"
    assert format_duration(213) == "3:33" and format_duration(3725) == "1:02:05"


def test_rag_document():
    name, body = rag_document(INFO, SUMMARY)
    assert name == f"YouTube - Agent Talk [{VID}].md"
    assert INFO.url in body and "3:33" in body and SUMMARY in body


class FakeRag:
    def __init__(self, existing):
        self.files = list(existing)
        self.uploads, self.deleted = [], []

    async def list_files(self):
        return self.files

    async def upload_text(self, display_name, text):
        self.uploads.append((display_name, text))
        return "new-file"

    async def delete_file(self, name):
        self.deleted.append(name)
        return {"status": "ok"}


@pytest.fixture
def fakes(monkeypatch):
    calls = []

    async def fetch(video_id):
        calls.append(("fetch", video_id))
        return INFO

    async def analyze(info):
        calls.append(("analyze", info.video_id))
        return SUMMARY

    rag = FakeRag([{"name": "old-file", "display_name": f"YouTube - Agent Talk [{VID}].md"},
                   {"name": "other", "display_name": "02_NLP Operations.pdf"}])
    monkeypatch.setattr(yt_agent, "fetch_video_info", fetch)
    monkeypatch.setattr(yt_agent, "analyze_video", analyze)
    monkeypatch.setattr(rag_engine_handler, "_initialized", True)
    monkeypatch.setattr(rag_engine_handler, "_corpus_name", "corpus")
    for name in ("list_files", "upload_text", "delete_file"):
        monkeypatch.setattr(rag_engine_handler, name, getattr(rag, name))
    return calls, rag


async def _run(text: str):
    sessions = InMemorySessionService()
    app = App(name="youtube_agent_app", root_agent=youtube_agent)
    runner = Runner(app=app, session_service=sessions)
    session = await sessions.create_session(app_name=app.name, user_id="u")
    events = []
    async for event in runner.run_async(
        user_id="u", session_id=session.id,
        new_message=types.Content(role="user", parts=[types.Part(text=text)]),
    ):
        if event.content and event.content.parts and any(p.text for p in event.content.parts):
            events.append(event)
    session = await sessions.get_session(app_name=app.name, user_id="u", session_id=session.id)
    return events, session.state


def _text(event) -> str:
    return "".join(p.text or "" for p in event.content.parts)


@pytest.mark.asyncio
async def test_video_url_confirms_first_then_summarises_into_rag(fakes):
    calls, rag = fakes
    events, state = await _run(f"Bitte zusammenfassen: https://youtu.be/{VID}")
    await yt_agent.wait_for_rag_saves()  # the RAG upload runs in the background

    # 1) immediate confirmation with the deterministic estimate, before the analysis
    confirmation, final = events
    assert confirmation.custom_metadata == {"ui": "notice"}
    assert "Agent Talk" in _text(confirmation) and "3:33" in _text(confirmation)
    assert format_estimate(estimate_seconds(213)) in _text(confirmation)
    assert calls == [("fetch", VID), ("analyze", VID)]

    # 2) summary stored in RAG, the older summary of the same video replaced
    assert rag.uploads[0][0] == f"YouTube - Agent Talk [{VID}].md"
    assert SUMMARY in rag.uploads[0][1]
    assert rag.deleted == ["old-file"]

    # 3) summary shown and kept for follow-up questions
    assert SUMMARY in _text(final) and "Wird im RAG gespeichert" in _text(final)
    assert state["last_video"]["summary"] == SUMMARY



@pytest.mark.asyncio
async def test_rag_upload_error_but_file_created_still_replaces_old(fakes, monkeypatch):
    """RAG Engine may create the file and still answer 502: no re-upload, old one replaced."""
    _, rag = fakes
    name = f"YouTube - Agent Talk [{VID}].md"

    async def slow_upload(display_name, text):
        rag.uploads.append((display_name, text))
        rag.files.append({"name": "new-file", "display_name": display_name})
        raise RuntimeError("502 Bad Gateway")

    monkeypatch.setattr(rag_engine_handler, "upload_text", slow_upload)
    await _run(f"https://youtu.be/{VID}")
    await yt_agent.wait_for_rag_saves()
    assert [u[0] for u in rag.uploads] == [name]  # uploaded once, never retried
    assert rag.deleted == ["old-file"]


@pytest.mark.asyncio
async def test_rag_upload_failure_keeps_old_summary(fakes, monkeypatch):
    _, rag = fakes

    async def failing_upload(display_name, text):
        raise RuntimeError("quota")

    monkeypatch.setattr(rag_engine_handler, "upload_text", failing_upload)
    await _run(f"https://youtu.be/{VID}")
    await yt_agent.wait_for_rag_saves()
    assert rag.deleted == []

@pytest.mark.asyncio
async def test_too_long_video_is_rejected(fakes, monkeypatch):
    calls, rag = fakes

    async def fetch(video_id):
        return VideoInfo(**{**INFO.__dict__, "duration_s": 5 * 3600})

    monkeypatch.setattr(yt_agent, "fetch_video_info", fetch)
    events, _ = await _run(f"https://www.youtube.com/watch?v={VID}")
    await yt_agent.wait_for_rag_saves()
    assert len(events) == 1 and "5:00:00" in _text(events[0])
    assert rag.uploads == []



@pytest.mark.asyncio
async def test_unknown_length_is_rejected(fakes, monkeypatch):
    calls, rag = fakes

    async def fetch(video_id):
        return VideoInfo(**{**INFO.__dict__, "duration_s": None})

    monkeypatch.setattr(yt_agent, "fetch_video_info", fetch)
    events, _ = await _run(f"https://youtu.be/{VID}")
    assert len(events) == 1 and "Länge" in _text(events[0])
    assert ("analyze", VID) not in calls and rag.uploads == []

@pytest.mark.asyncio
async def test_unavailable_video(fakes, monkeypatch):
    async def fetch(video_id):
        raise ValueError(f"Video {video_id} ist nicht öffentlich verfügbar (404).")

    monkeypatch.setattr(yt_agent, "fetch_video_info", fetch)
    events, _ = await _run(f"https://youtu.be/{VID}")
    assert len(events) == 1 and "nicht öffentlich" in _text(events[0])


class EchoLlm(BaseLlm):
    requests: list[LlmRequest] = []

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        self.requests.append(llm_request)
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text="Schick mir den Link.")]))


@pytest.mark.asyncio
async def test_text_without_url_goes_to_chat(fakes, monkeypatch):
    calls, _ = fakes
    llm = EchoLlm(model="fake", requests=[])
    monkeypatch.setattr(LlmAgent, "canonical_model", property(lambda self: llm))
    events, _ = await _run("Kannst du ein Video zusammenfassen?")
    assert _text(events[-1]) == "Schick mir den Link."
    assert calls == []  # no video pipeline
    assert "YouTube Research Agent" in str(llm.requests[0].config.system_instruction)
