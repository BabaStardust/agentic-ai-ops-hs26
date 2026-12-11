"""YouTube video research: recognise a URL, estimate the run time, let Gemini
watch the video and store the summary in the RAG corpus.

Lightweight by design: no download, no transcript library. Gemini fetches the
public video itself from the YouTube URL (``file_data``), with low media
resolution (~100 tokens per video second instead of ~300).

Metadata comes from two plain HTTP requests: YouTube oEmbed (title, channel)
and the watch page (``lengthSeconds``). If the watch page is not reachable
(e.g. consent page from a cloud IP), the duration is derived from Gemini's
token count for the video.
"""

from __future__ import annotations

import asyncio
import json
import math
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date
from functools import cache

import structlog
from google import genai
from google.genai import types

from app import config

logger = structlog.get_logger(__name__)

# ── URL recognition ─────────────────────────────────────────────────────────

# watch?v=, youtu.be/, shorts/, live/, embed/ – the id is always 11 characters.
_YOUTUBE_URL = re.compile(
    r"(?:https?://)?(?:www\.|m\.|music\.)?"
    r"(?:youtube\.com/(?:watch\?(?:[^\s#]*&)?v=|shorts/|live/|embed/)|youtu\.be/)"
    r"([A-Za-z0-9_-]{11})(?![A-Za-z0-9_-])"
)


def extract_video_id(text: str) -> str | None:
    """Return the id of the first YouTube video URL in *text*, else None."""
    match = _YOUTUBE_URL.search(text or "")
    return match.group(1) if match else None


def watch_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


# ── Run-time estimate (deterministic) ───────────────────────────────────────

# Calibrated with gemini-3.5-flash in europe-west3 on 11.12.2026: a 19 s video took
# 7 s, a 213 s video 301 s (~1.4 s per video second). Gemini's latency there varies
# a lot, so the factors lean towards the upper end.
ESTIMATE_BASE_S = 20           # metadata lookup, request, model start-up
ESTIMATE_PER_VIDEO_S = 1.5     # analysis per second of video (low media resolution)
ESTIMATE_UNKNOWN_DURATION_S = 600  # assumed video length when it cannot be determined

MAX_VIDEO_S = int(config.YOUTUBE_MAX_MINUTES) * 60

# Low media resolution: ~66 tokens per frame (1 fps) + 32 audio tokens per second;
# used to derive the duration from Gemini's token count when the page is unavailable.
TOKENS_PER_VIDEO_S = 105


def estimate_seconds(duration_s: int | None) -> int:
    """Expected time in seconds until the summary is shown, for a *duration_s* video.

    Pure function of the duration: the same video always gets the same estimate.
    The RAG upload runs afterwards in the background and is not included.
    """
    duration = ESTIMATE_UNKNOWN_DURATION_S if duration_s is None else max(0, duration_s)
    raw = ESTIMATE_BASE_S + ESTIMATE_PER_VIDEO_S * duration
    return int(math.ceil(raw / 15) * 15)  # round up to 15 s steps


def format_duration(seconds: int) -> str:
    """117 -> '1:57', 3725 -> '1:02:05'."""
    h, rest = divmod(int(seconds), 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def format_estimate(seconds: int) -> str:
    """Human-readable estimate: 'ca. 45 Sekunden' / 'ca. 3 Minuten'."""
    if seconds < 90:
        return f"ca. {seconds} Sekunden"
    return f"ca. {math.ceil(seconds / 60)} Minuten"


# ── Metadata ────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class VideoInfo:
    video_id: str
    url: str
    title: str
    channel: str
    duration_s: int | None
    duration_source: str  # "page", "tokens" or "unknown"


_HTTP_HEADERS = {"User-Agent": "Mozilla/5.0 (agentic-team)", "Accept-Language": "en"}


def _http_get(url: str, timeout: float = 10) -> bytes:
    req = urllib.request.Request(url, headers=_HTTP_HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 – fixed YouTube hosts
        return resp.read()


def _oembed(url: str) -> dict:
    query = urllib.parse.urlencode({"url": url, "format": "json"})
    return json.loads(_http_get(f"https://www.youtube.com/oembed?{query}"))


def _duration_from_page(url: str) -> int | None:
    html = _http_get(url).decode("utf-8", "ignore")
    match = re.search(r'"lengthSeconds":"(\d+)"', html)
    return int(match.group(1)) if match else None


@cache
def _genai_client() -> genai.Client:
    """One shared client. A throw-away client can be garbage-collected (and its
    HTTP connection closed) while its request is still running."""
    if config.USE_ENTERPRISE:
        return genai.Client(
            vertexai=True, project=config.GOOGLE_CLOUD_PROJECT, location=config.GOOGLE_CLOUD_LOCATION
        )
    return genai.Client()


def _video_part(url: str) -> types.Part:
    return types.Part(file_data=types.FileData(file_uri=url, mime_type="video/*"))


def _duration_from_tokens(url: str) -> int | None:
    tokens = _genai_client().models.count_tokens(
        model=config.DEFAULT_LLM_MODEL,
        contents=types.Content(role="user", parts=[_video_part(url)]),
    ).total_tokens
    return round(tokens / TOKENS_PER_VIDEO_S) if tokens else None


def _fetch_video_info_sync(video_id: str) -> VideoInfo:
    url = watch_url(video_id)
    try:
        meta = _oembed(url)
    except Exception as e:
        # oEmbed answers 401/404 for private, deleted or non-embeddable videos.
        raise ValueError(f"Video {video_id} ist nicht öffentlich verfügbar ({e}).") from e

    duration, source = None, "unknown"
    for name, getter in (("page", _duration_from_page), ("tokens", _duration_from_tokens)):
        try:
            duration = getter(url)
        except Exception:
            logger.warning("Video duration lookup failed", source=name, video_id=video_id, exc_info=True)
            continue
        if duration:
            source = name
            break
    return VideoInfo(
        video_id=video_id,
        url=url,
        title=str(meta.get("title") or video_id),
        channel=str(meta.get("author_name") or ""),
        duration_s=duration,
        duration_source=source,
    )


async def fetch_video_info(video_id: str) -> VideoInfo:
    """Title, channel and duration of a public video. Raises ValueError if unavailable."""
    return await asyncio.to_thread(_fetch_video_info_sync, video_id)


# ── Analysis ────────────────────────────────────────────────────────────────

ANALYSIS_PROMPT = """\
Du bist ein Research-Assistent. Fasse das Video «{title}» ({channel}) auf Deutsch zusammen.
Arbeite nur mit dem, was im Video gesagt oder gezeigt wird (Ton und Bild, z. B. Folien).

Format (Markdown):
## TL;DR
Ein bis zwei Sätze.
## Kernaussagen
5–10 Punkte, jeweils mit Zeitmarke (mm:ss) am Anfang.
## Gezeigte Inhalte
Folien, Code, Diagramme oder Demos, falls vorhanden (sonst weglassen).
## Fazit
Zwei bis drei Sätze: Für wen ist das Video nützlich, was fehlt?
"""


def analysis_timeout_s(duration_s: int | None) -> int:
    """Timeout of the Gemini call: twice the estimate plus a reserve."""
    return 2 * estimate_seconds(duration_s) + 120


def _analyze_sync(info: VideoInfo) -> str:
    response = _genai_client().models.generate_content(
        model=config.DEFAULT_LLM_MODEL,
        contents=types.Content(
            role="user",
            parts=[_video_part(info.url), types.Part(text=ANALYSIS_PROMPT.format(title=info.title, channel=info.channel or "unbekannter Kanal"))],
        ),
        config=types.GenerateContentConfig(
            media_resolution=types.MediaResolution.MEDIA_RESOLUTION_LOW,
            http_options=types.HttpOptions(timeout=analysis_timeout_s(info.duration_s) * 1000),
        ),
    )
    text = (response.text or "").strip()
    if not text:
        raise RuntimeError("Gemini lieferte keine Zusammenfassung.")
    return text


async def analyze_video(info: VideoInfo) -> str:
    """Let Gemini watch the video and return a Markdown summary."""
    return await asyncio.to_thread(_analyze_sync, info)


# ── RAG document ────────────────────────────────────────────────────────────

def rag_document(info: VideoInfo, summary: str) -> tuple[str, str]:
    """Display name and Markdown body of the RAG entry for a video summary."""
    safe_title = re.sub(r'[\\/:*?"<>|\s]+', " ", info.title).strip()[:80] or info.video_id
    display_name = f"YouTube - {safe_title} [{info.video_id}].md"
    duration = format_duration(info.duration_s) if info.duration_s else "unbekannt"
    body = (
        f"# {info.title}\n\n"
        f"- Quelle: YouTube-Video {info.url}\n"
        f"- Kanal: {info.channel or 'unbekannt'}\n"
        f"- Länge: {duration}\n"
        f"- Zusammengefasst am: {date.today().isoformat()} (Gemini, YouTube Research Agent)\n\n"
        f"{summary}\n"
    )
    return display_name, body
