"""YouTube Research Agent – summarises YouTube videos and stores them in the RAG corpus.

Graph::

    START -> route_input --"video"--> process_video
                         \\--"chat"---> youtube_chat (LlmAgent with RAG search)

``process_video`` is deterministic code, not an LLM agent, so the user gets an
immediate confirmation with a computed time estimate before the slow part:

1. recognise the URL and read title, channel and duration (oEmbed, watch page),
2. send the confirmation with ``estimate_seconds(duration)`` (pure formula),
3. let Gemini watch the video (``file_data`` with the YouTube URL),
4. show the summary,
5. add it as a Markdown document to the RAG corpus (RAG_Zuerich) in the
   background, replacing an earlier summary of the same video. RAG Engine
   answers an upload only after chunking and embedding it, which takes minutes.

Follow-up questions without a URL go to ``youtube_chat``, which answers from the
last summary (session state) and searches the RAG corpus for earlier videos.
"""

from __future__ import annotations

import asyncio
import time

import structlog
from google.adk import Context, Event, Workflow
from google.adk.agents import LlmAgent
from google.adk.utils.content_utils import extract_text_from_content

from app import config
from app.context.rag.rag_engine_handler import rag_engine_handler
from app.context.rag.rag_tools import RAG_TOOLS
from app.context.youtube.youtube_tools import (
    MAX_VIDEO_S,
    analyze_video,
    estimate_seconds,
    extract_video_id,
    fetch_video_info,
    format_duration,
    format_estimate,
    rag_document,
)

logger = structlog.get_logger(__name__)

# Marks an event the UI shows as its own bubble while the turn goes on.
NOTICE = {"ui": "notice"}


def route_input(ctx: Context, node_input: object) -> Event:
    """Route YouTube URLs to the video pipeline, everything else to the chat agent."""
    text = extract_text_from_content(ctx.get_invocation_context().user_content, splitter=" ")
    video_id = extract_video_id(text)
    if video_id:
        return Event(route="video", output=video_id)
    return Event(route="chat", output=text)


# Running RAG uploads (kept referenced so they are not garbage-collected).
_rag_saves: set[asyncio.Task] = set()


async def _replace_in_rag(video_id: str, display_name: str, body: str) -> None:
    """Upload the summary, then drop older summaries of the same video."""
    try:
        old = [f["name"] for f in await rag_engine_handler.list_files()
               if f"[{video_id}]" in (f.get("display_name") or "")]
        try:
            await rag_engine_handler.upload_text(display_name, body)
        except Exception:
            # RAG Engine often creates the file but answers only after minutes,
            # or with a 502. Look before calling it a failure (never re-upload:
            # every attempt would create another copy).
            current = [f["name"] for f in await rag_engine_handler.list_files()
                       if f.get("display_name") == display_name and f["name"] not in old]
            if not current:
                raise
            logger.info("RAG upload answered with an error, but the file exists", video_id=video_id)
        for name in old:
            await rag_engine_handler.delete_file(name)
        logger.info("Video summary saved to RAG", video_id=video_id, replaced=len(old))
    except Exception:
        logger.warning("Saving video summary to RAG failed", video_id=video_id, exc_info=True)


def save_to_rag_in_background(video_id: str, display_name: str, body: str) -> str:
    """Start the RAG upload without waiting for it. Returns a status line for the user."""
    if not rag_engine_handler.available:
        return "⚠️ Kein RAG-Korpus verfügbar – die Zusammenfassung wurde nicht gespeichert."
    task = asyncio.create_task(_replace_in_rag(video_id, display_name, body))
    _rag_saves.add(task)
    task.add_done_callback(_rag_saves.discard)
    return (
        f"📚 Wird im RAG gespeichert als «{display_name}» – das läuft im Hintergrund und "
        "dauert einige Minuten (eine frühere Zusammenfassung dieses Videos wird ersetzt)."
    )


async def wait_for_rag_saves() -> None:
    """Wait for running RAG uploads (tests, shutdown)."""
    if _rag_saves:
        await asyncio.gather(*_rag_saves)


async def process_video(ctx: Context, node_input: str):
    """Confirm with an estimate, analyse the video, store the summary in RAG."""
    video_id = node_input
    started = time.monotonic()
    try:
        info = await fetch_video_info(video_id)
    except ValueError as e:
        yield Event(message=f"⚠️ {e} Bitte prüfe den Link.", output=None)
        return

    # Fail closed: without a known length the cost of the analysis is unbounded.
    if not info.duration_s:
        yield Event(
            message=(
                f"⚠️ Die Länge von «{info.title}» lässt sich nicht bestimmen (z. B. ein "
                "Livestream). Ich analysiere nur Videos mit bekannter Länge."
            ),
            output=None,
        )
        return

    if info.duration_s > MAX_VIDEO_S:
        yield Event(
            message=(
                f"⚠️ «{info.title}» ist {format_duration(info.duration_s)} lang. Ich analysiere "
                f"Videos bis {config.YOUTUBE_MAX_MINUTES} Minuten."
            ),
            output=None,
        )
        return

    estimate = estimate_seconds(info.duration_s)
    length = format_duration(info.duration_s)
    yield Event(
        message=(
            f"🎬 Video erhalten: **{info.title}** ({info.channel or 'YouTube'}, {length}).\n\n"
            f"Ich schaue es mir an, fasse es zusammen und speichere die Zusammenfassung im RAG. "
            f"Geschätzte Dauer: **{format_estimate(estimate)}**."
        ),
        custom_metadata=NOTICE,
    )

    try:
        summary = await analyze_video(info)
    except Exception as e:
        logger.warning("Video analysis failed", video_id=video_id, exc_info=True)
        yield Event(message=f"⚠️ Die Analyse von «{info.title}» ist fehlgeschlagen: {e}", output=None)
        return

    display_name, body = rag_document(info, summary)
    rag_status = save_to_rag_in_background(video_id, display_name, body)

    ctx.state["last_video"] = {"title": info.title, "url": info.url, "summary": summary}
    elapsed = round(time.monotonic() - started)
    yield Event(
        message=(
            f"### {info.title}\n{info.url}\n\n{summary}\n\n---\n"
            f"{rag_status} Dauer: {format_duration(elapsed)} (geschätzt {format_estimate(estimate)})."
        ),
        output=summary,
    )


youtube_chat = LlmAgent(
    name="youtube_chat",
    model=config.default_llm(),
    description="Answers follow-up questions about summarised YouTube videos.",
    instruction="""\
You are the YouTube Research Agent. Users send a YouTube link and get a summary,
which is also stored in the document corpus (RAG).

The message you are answering contains no YouTube link.
- If the user wants a video analysed, ask them to paste the YouTube URL
  (youtube.com/watch?v=…, youtu.be/…, /shorts/…).
- Answer follow-up questions from the last video summary below. For earlier
  videos or other topics, call `search_documents` and answer from the hits.
- Answer in the language of the user, concise, and name the video you refer to.

Last video summary (may be empty):
{last_video?}
""",
    tools=RAG_TOOLS,
)


youtube_agent = Workflow(
    name="youtube_agent",
    description="Summarises YouTube videos with Gemini and stores the summaries in the RAG corpus.",
    edges=[
        ("START", route_input),
        (route_input, {"video": process_video, "chat": youtube_chat}),
    ],
)
