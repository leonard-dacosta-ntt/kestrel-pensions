"""Classic RAG: retrieval is hard-wired, the LLM is called exactly once."""

from __future__ import annotations

from openai import OpenAI

from ai_chat_2026_12.rag.prompts import CLASSIC_PROMPT
from ai_chat_2026_12.rag.service import RagService

HISTORY_TURNS = 6  # how many past messages to include for follow-up questions


def answer(
    llm: OpenAI,
    model: str,
    rag: RagService,
    question: str,
    history: list[dict] | None = None,
) -> str:
    """Classic RAG: retrieve once using the raw question, then make ONE model call with the passages pasted in (plus the
    last few messages so follow-up questions work). Contrast with the agent, which decides for itself when to search.
    """
    context = rag.search_text(question)  # 1) always retrieve, with the raw question
    past = [{"role": m["role"], "content": m["content"]} for m in (history or [])[-HISTORY_TURNS:]]
    response = llm.responses.create(  # 2) one LLM call, context pasted in
        model=model,
        instructions=CLASSIC_PROMPT,
        input=past + [{"role": "user", "content": f"Context:\n{context}\n\nQuestion: {question}"}],
    )
    return response.output_text
