"""Course Tutor as an ADK agent folder, for `adk eval` and `adk web` (Hands-on 14).

ADK loads ``root_agent`` from ``<folder>/agent.py``; the agent itself lives in
``app/agent_repo/course_tutor``. Run from the repo root (see evals/README.md).
"""

from app.agent_repo.course_tutor import course_tutor as root_agent

__all__ = ["root_agent"]
