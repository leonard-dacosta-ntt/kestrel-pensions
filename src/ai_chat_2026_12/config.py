"""Application settings: the ONE place that reads environment variables.

Everything else receives a `Settings` object (or values from it), so there is no
scattered `os.getenv(...)` and no duplicated endpoint/URL handling.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache

from dotenv import load_dotenv


class ConfigError(RuntimeError):
    """Raised when required configuration is missing."""


@dataclass(frozen=True)
class Settings:
    # --- Azure OpenAI (required) ---
    """All settings in one immutable object: the Azure OpenAI details, the RAG tuning numbers, the network timeouts
    and the embedded vector database. Nothing else in the project reads environment variables.
    """

    azure_endpoint: str
    api_key: str
    chat_model: str  # name of the chat DEPLOYMENT
    embedding_model: str  # name of the embedding DEPLOYMENT

    # --- RAG tuning ---
    chunk_size: int = 1000
    chunk_overlap: int = 200
    top_k: int = 4
    embed_batch_size: int = 64

    # --- Network: the OpenAI client's defaults (5 s to connect) are too tight for a slow or proxied network ---
    connect_timeout: float = 30.0
    request_timeout: float = 120.0
    max_retries: int = 3

    # --- Weaviate ---
    collection: str = "DocumentChunksStrandsAgenticRag"
    weaviate_data_path: str = ".weaviate_data"
    weaviate_version: str = "1.32.0"
    weaviate_http_port: int = 8079
    weaviate_grpc_port: int = 50050

    def http_options(self) -> dict:
        """Timeouts and retries for every OpenAI-compatible client, in one place."""
        import httpx

        return {
            "timeout": httpx.Timeout(self.request_timeout, connect=self.connect_timeout),
            "max_retries": self.max_retries,
        }

    @property
    def openai_base_url(self) -> str:
        """Azure's OpenAI-compatible API root, however the endpoint was written."""
        return f"{self.azure_endpoint}/openai/v1/"

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> Settings:
        """Build settings from environment variables (tests pass a plain dict instead).

        Raises ConfigError listing EVERY missing required variable at once, and normalises the endpoint so it works
        whether or not it already ends in /openai/v1.
        """
        required = {
            "AZURE_OPENAI_ENDPOINT": env.get("AZURE_OPENAI_ENDPOINT"),
            "AZURE_OPENAI_API_KEY": env.get("AZURE_OPENAI_API_KEY"),
            "AZURE_COMPLETION_MODEL": env.get("AZURE_COMPLETION_MODEL"),
        }
        missing = [name for name, value in required.items() if not value]
        if missing:
            raise ConfigError(f"Missing environment variables: {', '.join(missing)}")

        endpoint = required["AZURE_OPENAI_ENDPOINT"].rstrip("/").removesuffix("/openai/v1")
        return cls(
            azure_endpoint=endpoint,
            api_key=required["AZURE_OPENAI_API_KEY"],
            chat_model=required["AZURE_COMPLETION_MODEL"],
            embedding_model=env.get("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "text-embedding-3-small"),
        )


@lru_cache
def get_settings() -> Settings:
    """Load `.env` and return the one shared Settings object (cached, so the file is read only once)."""
    load_dotenv()
    return Settings.from_env()
