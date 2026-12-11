"""Agent registry – maps agent_id to agents/workflows and display metadata.

To add a new agent:
  1. Create a new sub-package under agent_repo/
  2. Import the agent here
  3. Add an entry to AGENT_REGISTRY
"""

from google.adk.workflow import BaseNode

from app.agent_repo.course_tutor import course_tutor
from app.agent_repo.greeting_agent import greeting_agent
from app.agent_repo.research_team import research_team
from app.agent_repo.summarizer_agent import summarizer_agent
from app.agent_repo.summarizer_reviewed import summarizer_reviewed


AGENT_REGISTRY: dict[str, dict] = {
    "greeting_agent": {
        "agent": greeting_agent,
        "label": "Welcome",
        "description": "Welcomes students and helps them get started.",
        "icon": "👋",
    },
    # Hands-on 1-3, 6-8
    "summarizer_agent": {
        "agent": summarizer_agent,
        "label": "Summarizer",
        "description": "Summarizes texts, uploads, web pages and arXiv papers.",
        "icon": "📝",
        "has_artifacts": True,
        "has_memory": True,
    },
    # Hands-on 4
    "research_team": {
        "agent": research_team,
        "label": "Research Team",
        "description": "Graph workflow: triage, parallel web/paper/OKF research, writer, reviewer.",
        "icon": "🧭",
    },
    # Hands-on 5
    "summarizer_reviewed": {
        "agent": summarizer_reviewed,
        "label": "Summarizer + Review",
        "description": "Summary reviewed by an external critic agent via A2A.",
        "icon": "🔍",
    },
    # Hands-on 9
    "course_tutor": {
        "agent": course_tutor,
        "label": "Course Tutor",
        "description": "Exam tutor answering from the OKF course knowledge base.",
        "icon": "🎓",
    },
}


def get_agent(agent_id: str) -> BaseNode:
    """Look up an agent by ID. Raises KeyError if not found."""
    entry = AGENT_REGISTRY[agent_id]
    return entry["agent"]


def list_agents() -> list[dict]:
    """Return metadata for all registered agents (for the UI).

    The UI also understands the optional flags ``has_artifacts``,
    ``has_memory`` and ``has_rag``; when set to True it shows the
    corresponding panel for that agent.
    """
    return [
        {
            "id": agent_id,
            "label": meta["label"],
            "description": meta["description"],
            "icon": meta["icon"],
            **{
                flag: True
                for flag in ("has_artifacts", "has_memory", "has_rag")
                if meta.get(flag)
            },
        }
        for agent_id, meta in AGENT_REGISTRY.items()
    ]
