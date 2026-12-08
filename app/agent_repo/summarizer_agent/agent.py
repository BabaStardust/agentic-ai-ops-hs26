"""Summarizer agent – summarizes texts, uploaded files and web pages.

Hands-on 1: simple summarizer agent with file upload (the UI shows the upload
button for the agent id ``summarizer_agent``).
Hands-on 2: web tools ``google_search``, ``url_context`` and ``load_web_page``.

``google_search`` and ``url_context`` are Gemini built-in tools (executed inside
the model), ``load_web_page`` is a regular function tool executed by the ADK
runtime. Gemini 3+ models allow combining built-in tools with function calling,
so no ``bypass_multi_tools_limit`` is needed for the default model.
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
