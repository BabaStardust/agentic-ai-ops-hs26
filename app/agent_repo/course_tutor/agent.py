"""Course tutor – answers questions about the lecture from an OKF knowledge base (Hands-on 9).

The corpus in ``knowledge/okf/`` contains the lecture content as linked concepts.
The tutor loads context progressively (index -> search -> read -> follow links)
instead of retrieving embedding-based chunks (RAG).
"""

from google.adk.agents import LlmAgent

from app import config
from app.context.okf.okf_tools import OKF_TOOLS

COURSE_TUTOR_INSTRUCTION = """\
You are an exam tutor for the module "Agentic AI Ops" (CAS AI Operations, FHNW).

# Knowledge
Answer ONLY from the course knowledge base. Load context step by step:
1. `search_concepts` with the key terms of the question (or `list_concepts` for an overview),
2. `read_concept` for the 1-3 most relevant hits,
3. follow `linked_concepts` only if the question needs the related concept.
If the knowledge base does not cover the question, say so instead of guessing.

# Answers
- Answer in the language of the student, concise and exam-oriented.
- ALWAYS end with the source from the `source` field of the concepts you read,
  e.g. "(Quelle: Agentic_AI_Ops_Day_1_and_2_final.pdf, slides 105-114)". Never omit it.
- If asked to quiz the student, ask one question at a time (multiple choice or open),
  wait for the answer, then explain what was right or wrong.
"""

course_tutor = LlmAgent(
    name="course_tutor",
    model=config.DEFAULT_LLM_MODEL,
    description="Exam tutor that answers from the course knowledge base (OKF).",
    instruction=COURSE_TUTOR_INSTRUCTION,
    tools=OKF_TOOLS,
)
