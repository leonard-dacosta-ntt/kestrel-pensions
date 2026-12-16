"""Chunking strategy and PDF parsing (pure functions, no network, easy to test)."""

from __future__ import annotations

import io
import re

from pypdf import PdfReader

from ai_chat_2026_12.rag.models import Chunk


def chunk_text(text: str, chunk_size: int = 1000, overlap: int = 200) -> list[str]:
    """Sentence-aware chunking: pack whole sentences up to `chunk_size` characters
    and carry the last `overlap` characters of sentences into the next chunk.

    * Why chunk: a whole page gives a blurry vector and wastes LLM context.
    * Why sentence-aware: cutting mid-sentence damages meaning.
    * Why overlap: facts that straddle a boundary stay intact in one of the chunks.
    """
    # Split into sentences; hard-cut any "sentence" longer than a whole chunk
    # (PDF text sometimes has no punctuation).
    sentences: list[str] = []
    for part in re.split(r"(?<=[.!?])\s+|\n{2,}", text):
        part = part.strip()
        for i in range(0, len(part), chunk_size):
            sentences.append(part[i : i + chunk_size])

    chunks: list[str] = []
    current: list[str] = []
    length = 0
    for sentence in filter(None, sentences):
        if current and length + len(sentence) + 1 > chunk_size:
            chunks.append(" ".join(current))
            # Start the next chunk with the last few sentences (<= overlap chars).
            tail: list[str] = []
            tail_len = 0
            for s in reversed(current):
                if tail_len + len(s) + 1 > overlap:
                    break
                tail.insert(0, s)
                tail_len += len(s) + 1
            # Drop overlap if it plus the new sentence would exceed the chunk size.
            while tail and tail_len + len(sentence) + 1 > chunk_size:
                tail_len -= len(tail.pop(0)) + 1
            current, length = tail, tail_len
        current.append(sentence)
        length += len(sentence) + 1
    if current:
        chunks.append(" ".join(current))
    return chunks


def extract_chunks(pdf_bytes: bytes, chunk_size: int, overlap: int) -> list[Chunk]:
    """Parse a PDF and chunk each page separately, so every chunk knows its page."""
    reader = PdfReader(io.BytesIO(pdf_bytes))
    return [
        Chunk(text=text, page=number)
        for number, page in enumerate(reader.pages, start=1)
        for text in chunk_text(page.extract_text() or "", chunk_size, overlap)
    ]
