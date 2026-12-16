"""Composition root: the one place where concrete objects are wired together."""

from __future__ import annotations

from functools import lru_cache

from ai_chat_2026_12.clients import get_openai_client, get_weaviate_client
from ai_chat_2026_12.config import get_settings
from ai_chat_2026_12.rag.embeddings import Embedder
from ai_chat_2026_12.rag.service import RagService
from ai_chat_2026_12.rag.vectorstore import VectorStore


@lru_cache
def get_rag(collection: str | None = None) -> RagService:
    """Build a RagService. Different use cases pass their own `collection` so their indexes never overwrite each other."""
    s = get_settings()
    return RagService(
        Embedder(get_openai_client(), s.embedding_model, s.embed_batch_size),
        VectorStore(get_weaviate_client(), collection or s.collection),
        chunk_size=s.chunk_size,
        chunk_overlap=s.chunk_overlap,
        top_k=s.top_k,
    )
