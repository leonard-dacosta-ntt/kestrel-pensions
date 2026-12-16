"""Factories for the external clients (OpenAI, Weaviate), created once and shared."""

from __future__ import annotations

import logging
from functools import lru_cache

import weaviate
from openai import OpenAI

from ai_chat_2026_12.config import get_settings

log = logging.getLogger(__name__)


@lru_cache
def get_openai_client() -> OpenAI:
    """The shared OpenAI-compatible client for Azure (chat and embeddings), created once with the timeouts
    and retries from config.py.
    """
    settings = get_settings()
    return OpenAI(api_key=settings.api_key, base_url=settings.openai_base_url, **settings.http_options())


@lru_cache
def get_weaviate_client() -> weaviate.WeaviateClient:
    """Reuse a running Weaviate if there is one, otherwise start an embedded one.

    The embedded process can outlive a Streamlit reload and keeps its ports busy,
    so a second `connect_to_embedded` would fail.
    """
    s = get_settings()
    try:
        existing = weaviate.connect_to_local(port=s.weaviate_http_port, grpc_port=s.weaviate_grpc_port)
        if existing.is_ready():
            return existing
        existing.close()
    except Exception as exc:
        log.info("No running vector database to reuse (%s); starting an embedded one", exc)
    return weaviate.connect_to_embedded(
        persistence_data_path=s.weaviate_data_path,
        version=s.weaviate_version,
    )
