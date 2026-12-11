"""Document agent – answers from the RAG Engine corpus RAG_Zuerich (Hands-on 9, RAG variant).

Answers only from the chunks that ``search_documents`` retrieves and names the
source documents. Documents are managed in the RAG panel of the web UI or in
the Cloud Console (Agent Platform -> RAG Engine).
"""

from google.adk.agents import LlmAgent

from app import config
from app.context.rag.rag_tools import RAG_TOOLS

RAG_AGENT_INSTRUCTION = """\
You answer questions from the document corpus "RAG_Zuerich".

# Retrieval
- ALWAYS call `search_documents` before answering. Use the key terms of the
  question; if the hits do not fit, search once more with other terms.
- Answer ONLY from the returned text chunks. If they do not cover the question,
  or the corpus is empty or unavailable, say so plainly instead of guessing.

# Answers
- Answer in the language of the user, concise and factual.
- End with the source documents you used, e.g. "(Quellen: bericht.pdf, faq.pdf)".
"""

rag_agent = LlmAgent(
    name="rag_agent",
    model=config.DEFAULT_LLM_MODEL,
    description="Answers questions from the RAG Engine corpus RAG_Zuerich.",
    instruction=RAG_AGENT_INSTRUCTION,
    tools=RAG_TOOLS,
)
