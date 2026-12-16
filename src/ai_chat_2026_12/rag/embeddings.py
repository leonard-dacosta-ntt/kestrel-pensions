"""Text -> vector, using the embedding model."""

from __future__ import annotations

from openai import OpenAI


class Embedder:
    """Turns text into vectors with the embedding deployment. Texts are sent in batches because one request accepts a
    limited number of inputs.
    """

    def __init__(self, client: OpenAI, model: str, batch_size: int = 64) -> None:
        self._client = client
        self._model = model
        self._batch_size = batch_size

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed texts (in batches, because one request accepts a limited number).

        Similar MEANING gives similar vectors, which is what makes semantic search work.
        """
        vectors: list[list[float]] = []
        for i in range(0, len(texts), self._batch_size):
            batch = texts[i : i + self._batch_size]
            response = self._client.embeddings.create(model=self._model, input=batch)
            vectors.extend(item.embedding for item in response.data)
        return vectors

    def embed_one(self, text: str) -> list[float]:
        """Embed a single text, such as a search query."""
        return self.embed([text])[0]
