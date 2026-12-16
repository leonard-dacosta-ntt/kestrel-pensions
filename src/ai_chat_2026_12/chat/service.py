"""Plain chat: stream a reply for a conversation. No UI code here."""

from __future__ import annotations

from collections.abc import Iterator

from ai_chat_2026_12.clients import get_openai_client
from ai_chat_2026_12.config import get_settings


def stream_reply(messages: list[dict]) -> Iterator[str]:
    """Yield the assistant's reply piece by piece for the given conversation."""
    stream = get_openai_client().responses.create(
        model=get_settings().chat_model,
        input=messages,
        stream=True,
    )
    for event in stream:
        if event.type == "response.output_text.delta":
            yield event.delta
