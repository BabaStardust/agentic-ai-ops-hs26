"""Summarizer agent – summarizes texts, uploaded files, web pages and papers.

Hands-on 1: simple summarizer agent with file upload (the UI shows the upload
    button for the agent id ``summarizer_agent``).
Hands-on 2: web tools ``google_search``, ``url_context`` and ``load_web_page``.
Hands-on 3: arXiv MCP server via ``McpToolset`` (Streamable HTTP).
Hands-on 6: user preferences in session state, last summary via ``output_key``.
Hands-on 7: Memory Bank via ``preload_memory`` + after-agent callback.
Hands-on 8: Markdown/PDF artifacts via ``save_*_artifact`` + ``load_artifacts``.

``google_search`` and ``url_context`` are Gemini built-in tools (executed inside
the model), all other tools are executed by the ADK runtime. Gemini 3+ models
allow combining built-in tools with function calling, so no
``bypass_multi_tools_limit`` is needed for the default model.

If the MCP server is not reachable, ADK logs a warning and the agent runs
without the arXiv tools.

Security (SSRF): ``load_web_page`` fetches arbitrary URLs chosen by the model,
so a prompt injection could target internal addresses (e.g. the Cloud Run
metadata server). Verified for google-adk 2.16.0 (pinned in uv.lock): ADK's
``_url_validator`` allows only http/https, blocks internal hostnames and
non-global IPs (incl. NAT64-embedded), pins the resolved IP and does not follow
redirects. Re-check this when downgrading/upgrading google-adk.
"""

from google.adk.agents import LlmAgent
from google.adk.tools import google_search, load_artifacts, preload_memory, url_context
from google.adk.tools.load_web_page import load_web_page
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StreamableHTTPConnectionParams

from app import config
from app.agent_repo.summarizer_agent.prompt import SUMMARIZER_AGENT_INSTRUCTION
from app.agent_repo.summarizer_agent.tools import (
    get_summary_preferences,
    save_markdown_artifact,
    save_pdf_artifact,
    save_session_to_memory,
    set_summary_preferences,
)


def arxiv_toolset() -> McpToolset:
    """Toolset for the arXiv MCP server (search_papers, get_paper)."""
    return McpToolset(
        connection_params=StreamableHTTPConnectionParams(url=config.ARXIV_MCP_URL),
    )


def create_summarizer_agent(name: str = "summarizer_agent") -> LlmAgent:
    """Build a summarizer agent.

    A factory instead of a module-level singleton, because an ADK agent can only
    have one parent: the agent team and the reviewed pipeline need their own copy.
    """
    return LlmAgent(
        name=name,
        model=config.DEFAULT_LLM_MODEL,
        description="Summarizes texts, uploaded documents, web pages and arXiv papers.",
        instruction=SUMMARIZER_AGENT_INSTRUCTION,
        tools=[
            # Hands-on 2 – web
            google_search,
            url_context,
            load_web_page,
            # Hands-on 3 – MCP
            arxiv_toolset(),
            # Hands-on 6 – state
            set_summary_preferences,
            get_summary_preferences,
            # Hands-on 7 – memory
            preload_memory,
            # Hands-on 8 – artifacts
            save_markdown_artifact,
            save_pdf_artifact,
            load_artifacts,
        ],
        output_key="last_summary",
        after_agent_callback=save_session_to_memory,
    )


summarizer_agent = create_summarizer_agent()
