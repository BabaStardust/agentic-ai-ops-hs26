"""Summarizer with external review via A2A (Hands-on 5).

Pipeline: summarizer -> summary_critic (external agent, reached via the A2A
protocol). The critic runs as its own service (a2a_agents/critic/server.py),
locally or on Hugging Face Spaces; its base URL comes from ``CRITIC_A2A_URL``.

``RemoteA2aAgent`` fetches the critic's agent card, then sends it the session
events it has not seen yet (user request + summary) as an A2A message and
streams the critique back into our session.
"""

import os

import httpx
from google.adk.a2a.agent import RemoteA2aAgent
from google.adk import Workflow

from app import config
from app.agent_repo.summarizer_agent.agent import create_summarizer_agent

AGENT_CARD_PATH = "/.well-known/agent-card.json"

# A private Hugging Face Space only answers requests with a HF access token.
_hf_token = os.getenv("CRITIC_HF_TOKEN")
_httpx_client = (
    httpx.AsyncClient(headers={"Authorization": f"Bearer {_hf_token}"}, timeout=120)
    if _hf_token
    else None
)

summary_critic = RemoteA2aAgent(
    name="summary_critic",
    agent_card=f"{config.CRITIC_A2A_URL.rstrip('/')}{AGENT_CARD_PATH}",
    description="External A2A agent that reviews summaries.",
    httpx_client=_httpx_client,
)



def build_pipeline(critic: RemoteA2aAgent) -> Workflow:
    """Summarizer followed by the external critic (a Workflow replaces the
    deprecated SequentialAgent in ADK 2)."""
    return Workflow(
        name="summarizer_reviewed",
        description="Summarizes and then lets an external critic agent review the summary.",
        edges=[("START", create_summarizer_agent("summarizer"), critic)],
    )


summarizer_reviewed = build_pipeline(summary_critic)
