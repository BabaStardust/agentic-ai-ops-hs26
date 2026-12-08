"""arXiv MCP server (Hands-on 3, Option A: own MCP server for a public API).

Exposes the public arXiv API (https://info.arxiv.org/help/api/) as MCP tools so
that the summarizer agent can find and summarize scientific papers.

Transport: Streamable HTTP, JSON-RPC 2.0, endpoint ``/mcp`` (MCP spec 2026-07-28).

Run locally:
    python mcp_servers/arxiv/server.py            # http://localhost:8080/mcp
Run in Docker:
    docker build -t arxiv-mcp mcp_servers/arxiv
    docker run --rm -p 8080:8080 arxiv-mcp
"""

from __future__ import annotations

import os
import re
from defusedxml import ElementTree as ET

import httpx
from mcp.server.mcpserver import MCPServer

ARXIV_API = "https://export.arxiv.org/api/query"
_NS = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
_ID_RE = re.compile(r"^(\d{4}\.\d{4,5}|[a-z\-]+(\.[A-Z]{2})?/\d{7})(v\d+)?$")
_MAX_RESULTS = 20

server = MCPServer(
    name="arxiv",
    instructions=(
        "Search and fetch scientific papers from arXiv. Use search_papers to find "
        "papers on a topic and get_paper to fetch the abstract of a known arXiv ID."
    ),
)


def _clean(text: str | None) -> str:
    return " ".join((text or "").split())


def _parse_entries(xml_text: str) -> list[dict]:
    root = ET.fromstring(xml_text)
    papers = []
    for entry in root.findall("a:entry", _NS):
        entry_id = _clean(entry.findtext("a:id", namespaces=_NS))
        pdf = next(
            (l.get("href") for l in entry.findall("a:link", _NS) if l.get("title") == "pdf"),
            None,
        )
        papers.append(
            {
                "arxiv_id": entry_id.rsplit("/abs/", 1)[-1],
                "title": _clean(entry.findtext("a:title", namespaces=_NS)),
                "authors": [
                    _clean(a.findtext("a:name", namespaces=_NS))
                    for a in entry.findall("a:author", _NS)
                ],
                "published": _clean(entry.findtext("a:published", namespaces=_NS))[:10],
                "primary_category": (
                    entry.find("arxiv:primary_category", _NS).get("term")
                    if entry.find("arxiv:primary_category", _NS) is not None
                    else None
                ),
                "abstract": _clean(entry.findtext("a:summary", namespaces=_NS)),
                "abs_url": entry_id,
                "pdf_url": pdf,
            }
        )
    return papers


async def _query(params: dict) -> list[dict]:
    async with httpx.AsyncClient(timeout=20, follow_redirects=False) as client:
        resp = await client.get(ARXIV_API, params=params)
        resp.raise_for_status()
    return _parse_entries(resp.text)


@server.tool()
async def search_papers(
    query: str,
    max_results: int = 5,
    sort_by: str = "relevance",
) -> list[dict]:
    """Search arXiv for scientific papers.

    Args:
        query: Search terms, e.g. "agentic AI memory". arXiv field prefixes such as
            ti: (title), au: (author), abs: (abstract) or cat: (category, e.g. cat:cs.AI)
            are supported.
        max_results: Number of papers to return (1-20).
        sort_by: "relevance", "submittedDate" (newest first) or "lastUpdatedDate".

    Returns:
        A list of papers with arxiv_id, title, authors, published date, category,
        abstract and links.
    """
    if sort_by not in {"relevance", "submittedDate", "lastUpdatedDate"}:
        sort_by = "relevance"
    max_results = max(1, min(int(max_results), _MAX_RESULTS))
    search = query if ":" in query else f"all:{query}"
    return await _query(
        {
            "search_query": search,
            "start": 0,
            "max_results": max_results,
            "sortBy": sort_by,
            "sortOrder": "descending",
        }
    )


@server.tool()
async def get_paper(arxiv_id: str) -> dict:
    """Fetch title, authors and abstract of one arXiv paper.

    Args:
        arxiv_id: The arXiv identifier, e.g. "2210.03629" or "2210.03629v3".

    Returns:
        The paper metadata, or an "error" key if the ID is invalid or unknown.
    """
    arxiv_id = arxiv_id.strip().removeprefix("arXiv:")
    if not _ID_RE.match(arxiv_id):
        return {"error": f"Invalid arXiv ID: {arxiv_id!r}"}
    papers = await _query({"id_list": arxiv_id})
    if not papers or not papers[0]["title"]:
        return {"error": f"Paper {arxiv_id} not found"}
    return papers[0]


if __name__ == "__main__":
    server.run(
        transport="streamable-http",
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "8080")),
    )
