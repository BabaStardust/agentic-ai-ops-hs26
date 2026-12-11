"""Research briefing team – graph-based workflow (Hands-on 4, OKF and RAG from Hands-on 9).

Use case: a user asks about a topic. Simple questions get a direct answer.
Research questions are investigated in parallel on the web, on arXiv, in the
team's own OKF knowledge base (``knowledge/okf/``) and in the RAG Engine corpus
RAG_Zuerich (both via custom function tools), then written up as a briefing that
a reviewer checks (with at most one revision).

Graph::

    START -> triage -> route_request --"direct"---> direct_answer
                                    \\--"research"-> web_researcher       --\\
                                                 |-> paper_researcher     --> collect_research (JoinNode)
                                                 |-> knowledge_researcher -/
                                                 \\-> rag_researcher -------/
    collect_research -> compile_research -> writer -> reviewer -> review_gate
    review_gate --"revise"--> writer            (cycle, max MAX_REVISIONS)
    review_gate --"done"----> publish

Shows the graph-based workflow features from the slides: conditional routing
with ``Event(route=...)``, parallel branches, ``JoinNode`` synchronisation,
a cycle, structured output schemas as data contracts and shared session state.

Why graph-based (and not collaborative or dynamic): the possible paths are known
in advance, the research steps are independent (parallel), and the review loop
must be bounded deterministically rather than left to an LLM coordinator.
"""

from __future__ import annotations

from typing import Literal

from google.adk import Context, Event, Workflow
from google.adk.agents import LlmAgent
from google.adk.tools import google_search
from google.adk.workflow import JoinNode
from pydantic import BaseModel, Field

from app import config
from app.agent_repo.summarizer_agent.agent import arxiv_toolset
from app.context.okf.okf_tools import OKF_TOOLS
from app.context.rag.rag_tools import RAG_TOOLS

MAX_REVISIONS = 1


# ---------------------------------------------------------------------------
# Data contracts (output schemas)
# ---------------------------------------------------------------------------

class TriageDecision(BaseModel):
    route: Literal["direct", "research"] = Field(
        description='"research" if the request needs current sources or scientific '
        'literature, otherwise "direct".'
    )
    topic: str = Field(description="The topic or question, rephrased as a precise research question.")


class Review(BaseModel):
    approved: bool = Field(description="True if the briefing is correct, complete and well sourced.")
    feedback: str = Field(description="Concrete improvements if not approved, else empty.")


# ---------------------------------------------------------------------------
# Agent nodes
# ---------------------------------------------------------------------------

triage = LlmAgent(
    name="triage",
    model=config.DEFAULT_LLM_MODEL,
    description="Decides whether a request needs research.",
    instruction=(
        "You triage requests for a research briefing team. Decide whether the user's "
        "request can be answered directly from general knowledge (greetings, definitions, "
        "simple questions) or needs research with current web sources and scientific papers. "
        "Rephrase the request as a precise question in the user's language.\n\n"
        "Context: this team supports engineers building agentic AI systems. Interpret "
        "ambiguous terms and abbreviations in the context of AI, LLMs and software "
        "engineering unless the user clearly means another field (e.g. MCP = Model "
        "Context Protocol, A2A = Agent2Agent protocol, RAG = Retrieval-Augmented Generation)."
    ),
    output_schema=TriageDecision,
)

direct_answer = LlmAgent(
    name="direct_answer",
    model=config.DEFAULT_LLM_MODEL,
    description="Answers simple questions directly.",
    instruction="Answer the question briefly and precisely in the language it is asked in.",
)

web_researcher = LlmAgent(
    name="web_researcher",
    model=config.DEFAULT_LLM_MODEL,
    description="Researches the topic on the web.",
    instruction=(
        "Research the question on the web with google_search. Return 5-8 key findings as "
        "bullet points, each with its source URL. Report only facts found in sources."
    ),
    tools=[google_search],
)

paper_researcher = LlmAgent(
    name="paper_researcher",
    model=config.DEFAULT_LLM_MODEL,
    description="Finds relevant scientific papers on arXiv.",
    instruction=(
        "Find the 3-5 most relevant scientific papers for the question with search_papers. "
        "For each paper return title, year, arXiv link and a two-sentence summary of the "
        "abstract. If the arXiv tools are unavailable, say so in one sentence."
    ),
    tools=[arxiv_toolset()],
)

knowledge_researcher = LlmAgent(
    name="knowledge_researcher",
    model=config.DEFAULT_LLM_MODEL,
    description="Looks the topic up in the team's OKF knowledge base.",
    instruction=(
        "Look the question up in the team's internal knowledge base (OKF). Load context "
        "step by step: search_concepts with the key terms, read_concept for the 1-3 most "
        "relevant hits, follow linked_concepts only if needed. Return 3-6 key findings as "
        "bullet points, each ending with its source in brackets, e.g. "
        "\"(OKF: memory-bank – Agentic_AI_Ops_Day_1.pdf, slides 105-114)\". "
        "If the knowledge base does not cover the question, say so in one sentence."
    ),
    tools=OKF_TOOLS,
)

rag_researcher = LlmAgent(
    name="rag_researcher",
    model=config.DEFAULT_LLM_MODEL,
    description="Searches the team's document corpus (RAG Engine).",
    instruction=(
        "Search the team's document corpus (RAG Engine) with search_documents, using the "
        "key terms of the question; search once more with other terms if the hits do not "
        "fit. Return 3-6 key findings as bullet points, each ending with its source "
        "document in brackets, e.g. \"(RAG: bericht.pdf)\". Report only what the chunks "
        "say. If the corpus is empty, unavailable or has nothing relevant, say so in one sentence."
    ),
    tools=RAG_TOOLS,
)

writer = LlmAgent(
    name="writer",
    model=config.DEFAULT_LLM_MODEL,
    description="Writes the research briefing.",
    instruction=(
        "Write a research briefing for the question: {topic}\n\n"
        "Use ONLY these research notes:\n{research_notes}\n\n"
        "Reviewer feedback to address (may be empty): {review_feedback?}\n\n"
        "Structure: TL;DR (one sentence), key findings (bullets), relevant papers, "
        "open questions, sources. Write in the language of the question."
    ),
    output_key="draft",
)

reviewer = LlmAgent(
    name="reviewer",
    model=config.DEFAULT_LLM_MODEL,
    description="Reviews the briefing against the research notes.",
    instruction=(
        "Review the briefing below against the research notes. Approve it if every claim "
        "is backed by the notes, sources are given and the question is answered.\n\n"
        "Question: {topic}\n\nResearch notes:\n{research_notes}\n\nBriefing:\n{draft}"
    ),
    output_schema=Review,
)


# ---------------------------------------------------------------------------
# Function nodes (deterministic)
# ---------------------------------------------------------------------------

def route_request(ctx: Context, node_input: dict) -> Event:
    """Route to direct answer or research, store the topic in session state."""
    decision = TriageDecision.model_validate(node_input)
    ctx.state["topic"] = decision.topic
    return Event(route=decision.route, output=decision.topic)


def compile_research(ctx: Context, node_input: dict) -> str:
    """Merge the parallel research results (JoinNode output keyed by node name)."""
    notes = (
        "## Web findings\n"
        f"{node_input.get('web_researcher', '(none)')}\n\n"
        "## Scientific papers\n"
        f"{node_input.get('paper_researcher', '(none)')}\n\n"
        "## Internal knowledge base (OKF)\n"
        f"{node_input.get('knowledge_researcher', '(none)')}\n\n"
        "## Document corpus (RAG)\n"
        f"{node_input.get('rag_researcher', '(none)')}"
    )
    ctx.state["research_notes"] = notes
    ctx.state["review_feedback"] = ""
    ctx.state["revisions"] = 0
    return notes


def review_gate(ctx: Context, node_input: dict) -> Event:
    """Accept the draft or send it back to the writer (bounded cycle)."""
    review = Review.model_validate(node_input)
    revisions = ctx.state.get("revisions", 0)
    if review.approved or revisions >= MAX_REVISIONS:
        return Event(route="done", output=ctx.state.get("draft", ""))
    ctx.state["revisions"] = revisions + 1
    ctx.state["review_feedback"] = review.feedback
    return Event(route="revise", output=review.feedback)


def publish(ctx: Context, node_input: str) -> Event:
    """Show the final briefing to the user."""
    revisions = ctx.state.get("revisions", 0)
    note = f"\n\n---\n*Reviewed briefing ({revisions} revision(s)).*"
    return Event(message=f"{node_input}{note}", output=node_input)


collect_research = JoinNode(name="collect_research")


research_team = Workflow(
    name="research_team",
    description="Research briefing team: triage, parallel web, paper, OKF and RAG research, writer, reviewer.",
    edges=[
        ("START", triage, route_request),
        (route_request, {"direct": direct_answer, "research": web_researcher}),
        (route_request, {"research": paper_researcher}),
        (route_request, {"research": knowledge_researcher}),
        (route_request, {"research": rag_researcher}),
        (web_researcher, collect_research),
        (paper_researcher, collect_research),
        (knowledge_researcher, collect_research),
        (rag_researcher, collect_research),
        (collect_research, compile_research, writer, reviewer, review_gate),
        (review_gate, {"revise": writer, "done": publish}),
    ],
)
