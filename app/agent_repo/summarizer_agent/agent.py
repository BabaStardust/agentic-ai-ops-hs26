"""Summarizer agent – summarizes texts, uploaded files and web pages.

Hands-on 1: simple summarizer agent with file upload (the UI shows the upload
button for the agent id ``summarizer_agent``).
Hands-on 2: web tools ``google_search``, ``url_context`` and ``load_web_page``.

``google_search`` and ``url_context`` are Gemini built-in tools (executed inside
the model), ``load_web_page`` is a regular function tool executed by the ADK
runtime. Gemini 3+ models allow combining built-in tools with function calling,
so no ``bypass_multi_tools_limit`` is needed for the default model.

Security (SSRF): ``load_web_page`` fetches arbitrary URLs chosen by the model,
so a prompt injection could target internal addresses (e.g. the Cloud Run
metadata server). Verified for google-adk 2.16.0 (pinned in uv.lock): ADK's
``_url_validator`` allows only http/https, blocks internal hostnames and
non-global IPs (incl. NAT64-embedded), pins the resolved IP and does not follow
redirects. Re-check this when downgrading/upgrading google-adk.
"""

from google.adk.agents import LlmAgent
from google.adk.tools import google_search, url_context
from google.adk.tools.load_web_page import load_web_page

from app import config
from app.agent_repo.summarizer_agent.prompt import SUMMARIZER_AGENT_INSTRUCTION


summarizer_agent = LlmAgent(
    name="summarizer_agent",
    model=config.DEFAULT_LLM_MODEL,
    description="Summarizes texts, uploaded documents and web pages.",
    instruction=SUMMARIZER_AGENT_INSTRUCTION,
    tools=[google_search, url_context, load_web_page],
)
