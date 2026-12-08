"""Summary critic – external agent exposed via the A2A protocol (Hands-on 5).

Evaluates a summary (ideally together with its source) and returns a structured
critique. It runs as an independent service with its own agent card, so any
A2A-capable agent system can call it – in our engine the ``summarizer_reviewed``
pipeline calls it via ``RemoteA2aAgent`` after the summarizer.

Run locally (uses the engine's .env / ADC):
    uv run python a2a_agents/critic/server.py          # http://localhost:8001
    curl http://localhost:8001/.well-known/agent-card.json

Deploy on Hugging Face Spaces (Docker SDK): see a2a_agents/critic/README.md.
On Hugging Face there is no GCP ADC, so it uses a Gemini API key:
    GOOGLE_GENAI_USE_VERTEXAI=FALSE, GOOGLE_API_KEY=<secret>
    PUBLIC_HOST=<user>-<space>.hf.space, PUBLIC_PORT=443, PUBLIC_PROTOCOL=https
"""

from __future__ import annotations

import os

import uvicorn
from google.adk.agents import LlmAgent
from google.adk.a2a.utils.agent_to_a2a import to_a2a

if os.getenv("K_SERVICE") is None and os.getenv("SPACE_ID") is None:
    # Local development: reuse the engine's .env (project, ADC, model).
    from dotenv import load_dotenv

    load_dotenv()

MODEL = os.getenv("CRITIC_LLM_MODEL", os.getenv("DEFAULT_LLM_MODEL", "gemini-3.5-flash"))

CRITIC_INSTRUCTION = """\
You are a strict but fair reviewer of summaries.

You receive a summary, usually together with the source text, URL or the user's request.
Evaluate the summary on these criteria, each with a score from 1 (poor) to 5 (excellent)
and one sentence of justification:

1. Faithfulness – every statement is supported by the source, nothing is invented.
2. Coverage – the key points of the source are included.
3. Conciseness – no redundancy, appropriate length.
4. Clarity – well structured and easy to understand.

If no source is provided, say that faithfulness can only be judged partially.

Output format (Markdown, in the language of the summary):
**Review** – overall score X/5
| Criterion | Score | Justification |
|---|---|---|
...
**Suggested improvements:** 1-3 concrete bullet points (or "none").
"""

critic_agent = LlmAgent(
    name="summary_critic",
    model=MODEL,
    description=(
        "Reviews summaries for faithfulness, coverage, conciseness and clarity and "
        "returns scores with concrete improvement suggestions."
    ),
    instruction=CRITIC_INSTRUCTION,
)

PORT = int(os.getenv("PORT", "8001"))

# The agent card advertises the public URL under which other agents reach us.
app = to_a2a(
    critic_agent,
    host=os.getenv("PUBLIC_HOST", "localhost"),
    port=int(os.getenv("PUBLIC_PORT", str(PORT))),
    protocol=os.getenv("PUBLIC_PROTOCOL", "http"),
)


if __name__ == "__main__":
    uvicorn.run(app, host=os.getenv("HOST", "127.0.0.1"), port=PORT)
