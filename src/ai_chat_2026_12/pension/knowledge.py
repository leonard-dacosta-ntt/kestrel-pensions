"""The pension assistant's knowledge base: the bundled scheme-rules PDF, indexed once into its own collection."""

from __future__ import annotations

from pathlib import Path

from ai_chat_2026_12.bootstrap import get_rag
from ai_chat_2026_12.rag.service import RagService

COLLECTION = "PensionSchemeRules"
PDF_PATH = Path(__file__).with_name("scheme_rules.pdf")


def get_scheme_rag() -> RagService:
    """The RagService for the scheme rules. It has its own collection, so it never overwrites other documents."""
    return get_rag(COLLECTION)


def ensure_indexed(rag: RagService | None = None) -> int:
    """Index the bundled PDF if the collection is empty (a no-op afterwards). Returns the number of chunks stored."""
    rag = rag or get_scheme_rag()
    if rag.count() == 0:
        return rag.index_pdf(PDF_PATH.read_bytes())
    return rag.count()
