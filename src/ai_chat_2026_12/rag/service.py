"""RagService: the facade the UI, the classic pipeline and the agent tools all use.

It composes Embedder + VectorStore and hides how indexing/retrieval work.
"""

from __future__ import annotations

from typing import Any

from ai_chat_2026_12.rag.chunking import extract_chunks
from ai_chat_2026_12.rag.embeddings import Embedder
from ai_chat_2026_12.rag.models import Hit, format_hits
from ai_chat_2026_12.rag.vectorstore import VectorStore


class RagService:
    """Facade over the embedder and the vector store: index a PDF, search it, inspect it.

    Everything else (the assistant's tools, the pages, the scripts) uses this and never touches the database directly.
    """

    def __init__(
        self,
        embedder: Embedder,
        store: VectorStore,
        *,
        chunk_size: int,
        chunk_overlap: int,
        top_k: int,
    ) -> None:
        self._embedder = embedder
        self._store = store
        self._chunk_size = chunk_size
        self._chunk_overlap = chunk_overlap
        self._top_k = top_k

    def index_pdf(self, pdf_bytes: bytes) -> int:
        """Parse, chunk, embed and store a PDF. Returns the number of chunks."""
        chunks = extract_chunks(pdf_bytes, self._chunk_size, self._chunk_overlap)
        if not chunks:
            return 0
        # Embed BEFORE resetting, so a failed embedding call can't wipe a good index.
        vectors = self._embedder.embed([c.text for c in chunks])
        self._store.reset()
        self._store.add(chunks, vectors)
        return len(chunks)

    def search(self, query: str, limit: int | None = None) -> list[Hit]:
        """The passages most similar in meaning to the query: `limit` of them, or `top_k` by default."""
        vector = self._embedder.embed_one(query)
        return self._store.search(vector, limit or self._top_k)

    def search_text(self, query: str) -> str:
        """Search and format the hits for an LLM prompt."""
        return format_hits(self.search(query))

    def count(self) -> int:
        """How many chunks are stored."""
        return self._store.count()

    def sample(self, limit: int) -> list[dict[str, Any]]:
        """Stored chunks together with their vectors, for the inspection view."""
        return self._store.sample(limit)
