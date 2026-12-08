"""Open Knowledge Format (OKF) knowledge base as ADK function tools (Hands-on 9).

ADK has no native OKF support yet, so the corpus is exposed via custom function
tools. Each concept is one Markdown file with YAML front matter::

    ---
    id: memory-bank
    title: "Memory Bank (long-term memory)"
    tags: [lecture-4]
    source: "Agentic_AI_Ops_Day_1.pdf, slides 105-114"
    links:
      - session-state
      - rag
    ---
    # Memory Bank ...

Progressive context loading: the agent first sees only the index (ids + titles),
searches or picks a concept, reads it, and follows its semantic links only when
needed – instead of stuffing the whole corpus (or top-k chunks) into the context.
No embeddings and no vector database are required.

The format follows the slide description (Markdown + YAML metadata + semantic
links); it was not checked against a published OKF specification.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import yaml

OKF_DIR = Path(
    os.getenv("OKF_DIR", Path(__file__).resolve().parents[3] / "knowledge" / "okf")
)
_FRONT_MATTER = re.compile(r"^---\n(.*?)\n---\n(.*)$", re.DOTALL)
_WORD = re.compile(r"[a-z0-9äöü]+")


@dataclass(frozen=True)
class Concept:
    id: str
    title: str
    tags: tuple[str, ...]
    source: str
    links: tuple[str, ...]
    body: str


@cache
def load_corpus(directory: Path = OKF_DIR) -> dict[str, Concept]:
    """Parse all ``*.md`` files of the corpus (cached for the process lifetime)."""
    corpus: dict[str, Concept] = {}
    for path in sorted(directory.glob("*.md")):
        match = _FRONT_MATTER.match(path.read_text(encoding="utf-8"))
        if not match:
            continue
        meta = yaml.safe_load(match.group(1)) or {}
        cid = str(meta.get("id") or path.stem)
        corpus[cid] = Concept(
            id=cid,
            title=str(meta.get("title", cid)),
            tags=tuple(meta.get("tags") or ()),
            source=str(meta.get("source", "")),
            links=tuple(meta.get("links") or ()),
            body=match.group(2).strip(),
        )
    return corpus


def list_concepts() -> dict:
    """List all concepts of the course knowledge base (id, title, tags).

    Call this first to get an overview, then read single concepts with read_concept.
    """
    return {
        "concepts": [
            {"id": c.id, "title": c.title, "tags": list(c.tags)} for c in load_corpus().values()
        ]
    }


def search_concepts(query: str, max_results: int = 5) -> dict:
    """Keyword search over titles, tags and content of the knowledge base.

    Args:
        query: Search words, e.g. "long term memory session".
        max_results: Maximum number of hits (1-10).

    Returns:
        Matching concepts (id, title, score), best first.
    """
    terms = set(_WORD.findall(query.lower()))
    if not terms:
        return {"results": []}
    hits = []
    for c in load_corpus().values():
        title_words = set(_WORD.findall(f"{c.id} {c.title} {' '.join(c.tags)}".lower()))
        body_words = _WORD.findall(c.body.lower())
        score = 3 * len(terms & title_words) + sum(body_words.count(t) for t in terms)
        if score:
            hits.append({"id": c.id, "title": c.title, "score": score})
    hits.sort(key=lambda h: h["score"], reverse=True)
    return {"results": hits[: max(1, min(int(max_results), 10))]}


def read_concept(concept_id: str) -> dict:
    """Read one concept: its content, source (slides) and linked concepts.

    Args:
        concept_id: The id from list_concepts or search_concepts, e.g. "memory-bank".

    Returns:
        The concept, or an error with the list of valid ids.
    """
    corpus = load_corpus()
    concept = corpus.get(concept_id.strip())
    if concept is None:
        return {"error": f"Unknown concept {concept_id!r}", "valid_ids": sorted(corpus)}
    return {
        "id": concept.id,
        "title": concept.title,
        "source": concept.source,
        "content": concept.body,
        "linked_concepts": [
            {"id": link, "title": corpus[link].title} for link in concept.links if link in corpus
        ],
    }


OKF_TOOLS = [list_concepts, search_concepts, read_concept]
