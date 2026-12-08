"""Custom function tools and callbacks of the summarizer agent.

Hands-on 6 (state & session): ``set_summary_preferences`` / ``get_summary_preferences``
    store user preferences as ``user:`` state (shared across the user's sessions);
    the instruction reads them via ``{user:summary_preferences?}``.
Hands-on 7 (memory bank): ``save_session_to_memory`` (after-agent callback) sends
    the session to the Memory Bank; ``preload_memory`` retrieves memories each turn.
Hands-on 8 (artifact service): ``save_markdown_artifact`` / ``save_pdf_artifact``
    store summaries as versioned artifacts in GCS; ``load_artifacts`` reads them.
"""

from __future__ import annotations

import re

import structlog
from fpdf import FPDF
from google.adk.agents.callback_context import CallbackContext
from google.adk.tools import ToolContext
from google.genai import types

logger = structlog.get_logger(__name__)

PREFERENCES_KEY = "user:summary_preferences"
_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")


# ---------------------------------------------------------------------------
# Hands-on 6 – state
# ---------------------------------------------------------------------------

def set_summary_preferences(
    tool_context: ToolContext,
    length: str = "",
    style: str = "",
    language: str = "",
) -> dict:
    """Store the user's preferences for future summaries.

    Call this when the user states how summaries should look in general
    (not for a one-off request).

    Args:
        length: Preferred length, e.g. "3 bullet points" or "max. 100 words".
        style: Preferred style or audience, e.g. "for managers", "technical".
        language: Preferred output language, e.g. "German".

    Returns:
        The stored preferences.
    """
    prefs = dict(tool_context.state.get(PREFERENCES_KEY) or {})
    for key, value in {"length": length, "style": style, "language": language}.items():
        if value:
            prefs[key] = value
    tool_context.state[PREFERENCES_KEY] = prefs
    return {"status": "ok", "summary_preferences": prefs}


def get_summary_preferences(tool_context: ToolContext) -> dict:
    """Return the user's stored summary preferences (empty if none were set)."""
    return {"summary_preferences": tool_context.state.get(PREFERENCES_KEY) or {}}


# ---------------------------------------------------------------------------
# Hands-on 7 – memory bank
# ---------------------------------------------------------------------------

async def save_session_to_memory(callback_context: CallbackContext) -> None:
    """After-agent callback: send the session to the Memory Bank (if configured)."""
    try:
        await callback_context.add_session_to_memory()
    except ValueError:
        # No memory service (e.g. GOOGLE_GENAI_USE_ENTERPRISE=FALSE) – nothing to do.
        return
    except Exception:
        logger.warning("Failed to add session to memory", exc_info=True)


# ---------------------------------------------------------------------------
# Hands-on 8 – artifacts
# ---------------------------------------------------------------------------

def _filename(name: str, extension: str) -> str:
    stem = _SAFE_NAME.sub("_", name.strip()).strip("._") or "summary"
    stem = stem.removesuffix(extension)
    return f"{stem[:80]}{extension}"


async def save_markdown_artifact(tool_context: ToolContext, filename: str, content: str) -> dict:
    """Save a text (e.g. a summary) as a Markdown artifact.

    Args:
        filename: File name without path, e.g. "adk_summary.md".
        content: The Markdown content to store.

    Returns:
        The stored file name and its version number.
    """
    name = _filename(filename, ".md")
    part = types.Part.from_bytes(data=content.encode("utf-8"), mime_type="text/markdown")
    version = await tool_context.save_artifact(name, part)
    return {"status": "ok", "filename": name, "version": version}


def _render_pdf(title: str, content: str) -> bytes:
    """Render simple Markdown (headings, bullets, paragraphs) into a PDF."""

    def latin1(text: str) -> str:
        # Core PDF fonts only cover Latin-1; replace typographic characters.
        text = (
            text.replace("–", "-").replace("—", "-").replace("’", "'")
            .replace("“", '"').replace("”", '"').replace("•", "-")
        )
        return text.encode("latin-1", "replace").decode("latin-1")

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.multi_cell(0, 8, latin1(title), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    for line in content.splitlines():
        stripped = line.strip()
        if not stripped:
            pdf.ln(3)
            continue
        if stripped.startswith("#"):
            pdf.set_font("Helvetica", "B", 13)
            pdf.multi_cell(0, 7, latin1(stripped.lstrip("#").strip()), new_x="LMARGIN", new_y="NEXT")
            continue
        pdf.set_font("Helvetica", "", 11)
        if stripped[:2] in ("- ", "* "):
            stripped = "- " + stripped[2:]
        pdf.multi_cell(0, 6, latin1(stripped.replace("**", "")), new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


async def save_pdf_artifact(
    tool_context: ToolContext, filename: str, title: str, content: str
) -> dict:
    """Save a text (e.g. a summary) as a PDF artifact.

    Args:
        filename: File name without path, e.g. "adk_summary.pdf".
        title: Title printed at the top of the PDF.
        content: The content (simple Markdown: headings, bullet points, paragraphs).

    Returns:
        The stored file name and its version number.
    """
    name = _filename(filename, ".pdf")
    part = types.Part.from_bytes(data=_render_pdf(title, content), mime_type="application/pdf")
    version = await tool_context.save_artifact(name, part)
    return {"status": "ok", "filename": name, "version": version}
