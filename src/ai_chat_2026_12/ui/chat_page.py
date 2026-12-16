"""Chat page: a plain chatbot."""

import logging

import streamlit as st

from ai_chat_2026_12.chat.service import stream_reply
from ai_chat_2026_12.config import get_settings
from ai_chat_2026_12.ui import theme
from ai_chat_2026_12.ui.components import AVATARS, clear_button, explain_failure, render_history
from ai_chat_2026_12.ui.theme import hero

log = logging.getLogger("chat.ui")

MESSAGES = "chat_messages"

SUGGESTIONS = [
    "💡 Explain a tricky concept simply",
    "✍️ Help me draft an email",
    "🐍 Write a Python snippet",
    "🍳 Suggest a quick dinner idea",
]


def render() -> None:
    """The plain Chat page: starter buttons, history, and a streamed reply from the model."""
    theme.page_width("narrow")
    messages: list[dict] = st.session_state.setdefault(MESSAGES, [])

    with st.sidebar:
        st.header("✨ AI Chat")
        st.caption(f"Model: `{get_settings().chat_model}`")
        st.metric("Messages", len(messages))
        if clear_button("chat_clear"):
            st.session_state[MESSAGES] = []
            st.rerun()

    prompt = st.chat_input("Ask me anything…")

    if not messages:
        hero("How can I help today?", "Pick a starter or type your own message below.")
        cols = st.columns(2)
        for i, suggestion in enumerate(SUGGESTIONS):
            if cols[i % 2].button(suggestion, width="stretch", key=f"s{i}"):
                prompt = suggestion

    render_history(messages)

    if prompt:
        messages.append({"role": "user", "content": prompt})
        with st.chat_message("user", avatar=AVATARS["user"]):
            st.markdown(prompt)
        with st.chat_message("assistant", avatar=AVATARS["assistant"]):
            try:
                with st.spinner("Thinking…"):
                    stream = stream_reply(messages)
                    first = next(stream, "")  # wait for the first token under the spinner
                reply = st.write_stream(_prepend(first, stream))
            except Exception as exc:
                log.exception("The chat model call failed")
                reply = explain_failure(exc)
                st.error(reply)
        messages.append({"role": "assistant", "content": reply})
        st.rerun()


def _prepend(first: str, rest):
    """Put an already-read first piece back in front of a stream, so the spinner can wait for the first token."""
    yield first
    yield from rest
