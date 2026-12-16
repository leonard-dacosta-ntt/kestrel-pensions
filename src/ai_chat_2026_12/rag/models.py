"""Plain data types shared by the RAG layers."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Chunk:
    """A piece of a document plus the page it came from: the unit that is embedded and stored."""

    text: str
    page: int


@dataclass(frozen=True)
class Hit:
    """A chunk returned by a vector search."""

    text: str
    page: int
    distance: float | None = None  # smaller = more similar


def format_hits(hits: list[Hit]) -> str:
    """Render hits for an LLM, each prefixed with its page so it can cite it."""
    if not hits:
        return "No relevant chunks found."
    return "\n\n".join(f"[Page {h.page}] {h.text}" for h in hits)
