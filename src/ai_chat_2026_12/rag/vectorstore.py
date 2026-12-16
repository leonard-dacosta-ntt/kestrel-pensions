"""Weaviate access. The only module that knows Weaviate's API."""

from __future__ import annotations

from typing import Any

from weaviate import WeaviateClient
from weaviate.classes.config import Configure, DataType, Property
from weaviate.classes.query import MetadataQuery

from ai_chat_2026_12.rag.models import Chunk, Hit


class VectorStore:
    """The only code that talks to Weaviate. One instance per collection, so different documents never mix."""

    def __init__(self, client: WeaviateClient, collection: str) -> None:
        self._client = client
        self._name = collection

    @property
    def _collection(self):
        """The Weaviate collection this store works on."""
        return self._client.collections.get(self._name)

    def reset(self) -> None:
        """Drop and recreate the collection so each upload starts empty."""
        if self._client.collections.exists(self._name):
            self._client.collections.delete(self._name)
        self._client.collections.create(
            name=self._name,
            # "none": we compute the vectors ourselves (bring your own vectors).
            vectorizer_config=Configure.Vectorizer.none(),
            properties=[
                Property(name="text", data_type=DataType.TEXT),
                Property(name="page", data_type=DataType.INT),
            ],
        )

    def add(self, chunks: list[Chunk], vectors: list[list[float]]) -> None:
        """Insert chunks with their vectors (we compute the vectors ourselves and hand them over)."""
        with self._collection.batch.dynamic() as batch:
            for chunk, vector in zip(chunks, vectors, strict=True):
                batch.add_object(properties={"text": chunk.text, "page": chunk.page}, vector=vector)

    def search(self, vector: list[float], limit: int) -> list[Hit]:
        """Nearest-neighbour search by vector. Each hit carries its distance: smaller means more similar."""
        result = self._collection.query.near_vector(
            near_vector=vector,
            limit=limit,
            return_metadata=MetadataQuery(distance=True),
        )
        return [
            Hit(
                text=o.properties["text"],
                page=o.properties["page"],
                distance=o.metadata.distance,
            )
            for o in result.objects
        ]

    def count(self) -> int:
        """Number of stored chunks (0 if the collection does not exist yet)."""
        if not self._client.collections.exists(self._name):
            return 0
        return self._collection.aggregate.over_all(total_count=True).total_count or 0

    def sample(self, limit: int) -> list[dict[str, Any]]:
        """Stored entries including their vectors (for the inspection UI)."""
        objects = self._collection.query.fetch_objects(limit=limit, include_vector=True).objects
        return [
            {
                "page": o.properties["page"],
                "text": o.properties["text"],
                "vector": o.vector["default"],
                "uuid": str(o.uuid),
            }
            for o in objects
        ]
