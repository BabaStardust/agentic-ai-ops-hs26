"""RAG Engine corpus as an ADK function tool (Hands-on 9, RAG variant).

Shared by the research team (branch ``rag_researcher``) and the document agent
``rag_agent``. The corpus is configured via ``RAG_CORPUS`` (RAG_Zuerich in
``europe-west6``); documents are imported in the Cloud Console or via the RAG
panel of the web UI.

Unlike OKF (``app/context/okf``), retrieval is embedding-based: the query is
embedded and the most similar chunks are returned, whatever document they are in.
"""

from __future__ import annotations

import structlog

from app.context.rag.rag_engine_handler import rag_engine_handler

logger = structlog.get_logger(__name__)

_MAX_TOP_K = 10


async def search_documents(query: str, top_k: int = 5) -> dict:
    """Semantic search in the document corpus (RAG Engine).

    Args:
        query: What to look for, as a short question or key terms. Any language.
        top_k: Number of text chunks to return (1-10).

    Returns:
        Matching chunks with their source document, best first, or an error
        if the corpus is not available.
    """
    top_k = max(1, min(int(top_k), _MAX_TOP_K))
    try:
        results = await rag_engine_handler.retrieve(query, top_k)
    except Exception as e:  # corpus missing, auth or quota errors: tell the model
        logger.warning("RAG retrieval failed", error=str(e))
        return {"error": f"Document corpus not available: {e}"}
    if not results:
        return {"results": [], "note": "No matching documents in the corpus."}
    return {"results": results}


RAG_TOOLS = [search_documents]
