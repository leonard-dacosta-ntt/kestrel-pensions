"""Tests for the sentence-aware chunker: empty text, size limits, long unpunctuated text and overlap."""

from ai_chat_2026_12.rag.chunking import chunk_text


def test_empty_text_gives_no_chunks():
    assert chunk_text("") == []


def test_short_text_is_one_chunk():
    assert chunk_text("Hello there. General Kenobi.") == ["Hello there. General Kenobi."]


def test_chunks_never_exceed_chunk_size():
    text = ("Sentence number one is here. " * 200) + "x" * 3500
    chunks = chunk_text(text, chunk_size=1000, overlap=200)
    assert len(chunks) > 1
    assert max(map(len, chunks)) <= 1000


def test_oversized_sentence_without_punctuation_is_split():
    chunks = chunk_text("x" * 3500, chunk_size=1000)
    assert [len(c) for c in chunks] == [1000, 1000, 1000, 500]


def test_consecutive_chunks_overlap():
    text = " ".join(f"Sentence {i} is about topic {i}." for i in range(100))
    chunks = chunk_text(text, chunk_size=300, overlap=100)
    assert len(chunks) > 2
    for a, b in zip(chunks, chunks[1:], strict=False):
        last_sentence = a.split(". ")[-1]
        assert last_sentence in b  # the tail of a chunk reappears in the next one
