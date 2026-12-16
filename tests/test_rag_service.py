"""RagService tested with fakes: no network, no Weaviate."""

from ai_chat_2026_12.rag.models import Chunk, Hit, format_hits
from ai_chat_2026_12.rag.service import RagService


class FakeEmbedder:
    """Embeds each text as a one-number vector (its length), so tests need no model."""

    def __init__(self):
        self.calls = 0

    def embed(self, texts):
        """One fake vector per text."""
        self.calls += 1
        return [[float(len(t))] for t in texts]

    def embed_one(self, text):
        """A fake vector for one text."""
        return self.embed([text])[0]


class FakeStore:
    """An in-memory stand-in for the vector database that records what it was asked to do."""

    def __init__(self):
        self.events = []
        self.added = []

    def reset(self):
        """Record that the collection was reset."""
        self.events.append("reset")

    def add(self, chunks, vectors):
        """Remember the chunks and vectors it was given."""
        self.events.append("add")
        self.added = list(zip(chunks, vectors, strict=True))

    def search(self, vector, limit):
        """Return one canned hit."""
        return [Hit(text="t", page=3, distance=0.1)][:limit]

    def count(self):
        """How many chunks were added."""
        return len(self.added)


def make(monkeypatch=None, chunks=()):
    """A RagService built from the fakes, with the chunker replaced by the given chunks."""
    import ai_chat_2026_12.rag.service as module

    module.extract_chunks = lambda data, size, overlap: list(chunks)
    embedder, store = FakeEmbedder(), FakeStore()
    rag = RagService(embedder, store, chunk_size=1000, chunk_overlap=200, top_k=4)
    return rag, embedder, store


def test_index_embeds_before_resetting_then_stores():
    rag, embedder, store = make(chunks=[Chunk("aa", 1), Chunk("bbb", 2)])
    assert rag.index_pdf(b"pdf") == 2
    assert store.events == ["reset", "add"]
    assert [v for _, v in store.added] == [[2.0], [3.0]]


def test_empty_pdf_leaves_the_existing_index_untouched():
    rag, embedder, store = make(chunks=[])
    assert rag.index_pdf(b"pdf") == 0
    assert store.events == [] and embedder.calls == 0


def test_search_text_cites_pages():
    rag, _, _ = make()
    assert rag.search_text("q") == "[Page 3] t"


def test_format_hits_with_no_results():
    assert format_hits([]) == "No relevant chunks found."
