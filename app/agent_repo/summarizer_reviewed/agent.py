"""Summarizer with external review via A2A (Hands-on 5).

Pipeline: summarizer -> summary_critic (external agent, reached via the A2A
protocol). The critic runs as its own service (a2a_agents/critic/server.py),
locally or as a private Cloud Run service; its base URL comes from ``CRITIC_A2A_URL``.

``RemoteA2aAgent`` fetches the critic's agent card, then sends it the session
events it has not seen yet (user request + summary) as an A2A message and
streams the critique back into our session.
"""

import os
import shutil
import subprocess
import time
from urllib.parse import urlparse

import httpx
from google.adk.a2a.agent import RemoteA2aAgent
from google.adk import Workflow

from app import config
from app.agent_repo.summarizer_agent.agent import create_summarizer_agent

AGENT_CARD_PATH = "/.well-known/agent-card.json"


class GoogleIdTokenAuth(httpx.Auth):
    """Adds a Google ID token for a private Cloud Run service (``--no-allow-unauthenticated``).

    On Cloud Run / with a service account the token comes from the metadata server
    (``fetch_id_token``); locally with user ADC it falls back to
    ``gcloud auth print-identity-token``. Tokens live 1 h, we refresh after 50 min.
    """

    def __init__(self, audience: str):
        self.audience = audience
        self._token = ""
        self._expires = 0.0

    def _fetch(self) -> str:
        try:
            import google.auth.transport.requests
            import google.oauth2.id_token

            return google.oauth2.id_token.fetch_id_token(
                google.auth.transport.requests.Request(), self.audience
            )
        except Exception:  # user credentials cannot mint ID tokens via the library
            gcloud = shutil.which("gcloud") or "/opt/homebrew/bin/gcloud"
            return subprocess.run(
                [gcloud, "auth", "print-identity-token"],
                capture_output=True, text=True, check=True, timeout=30,
            ).stdout.strip()

    def auth_flow(self, request):
        if time.time() > self._expires:
            self._token = self._fetch()
            self._expires = time.time() + 50 * 60
        request.headers["Authorization"] = f"Bearer {self._token}"
        yield request


def _critic_http_client(base_url: str) -> httpx.AsyncClient | None:
    """Private Cloud Run -> Google ID token; private HF Space -> HF token; else none."""
    if urlparse(base_url).hostname and urlparse(base_url).hostname.endswith(".run.app"):
        return httpx.AsyncClient(auth=GoogleIdTokenAuth(base_url), timeout=120)
    hf_token = os.getenv("CRITIC_HF_TOKEN")
    if hf_token:
        return httpx.AsyncClient(headers={"Authorization": f"Bearer {hf_token}"}, timeout=120)
    return None


_critic_url = config.CRITIC_A2A_URL.rstrip("/")

summary_critic = RemoteA2aAgent(
    name="summary_critic",
    agent_card=f"{_critic_url}{AGENT_CARD_PATH}",
    description="External A2A agent that reviews summaries.",
    httpx_client=_critic_http_client(_critic_url),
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
