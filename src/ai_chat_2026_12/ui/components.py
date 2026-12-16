"""UI pieces used by more than one page."""

from __future__ import annotations

import streamlit as st

AVATARS = {"user": "🧑‍💻", "assistant": "✨"}


def render_message(message: dict) -> None:
    """Draw one chat message; assistant messages may carry retrieved `chunks`."""
    with st.chat_message(message["role"], avatar=AVATARS[message["role"]]):
        st.markdown(message["content"])
        if message.get("chunks"):
            with st.expander("Retrieved chunks for this question"):
                st.text(message["chunks"])


def render_history(messages: list[dict]) -> None:
    """Draw every message of a conversation."""
    for message in messages:
        render_message(message)


def clear_button(key: str) -> bool:
    """Sidebar 'clear' button; True when it was clicked."""
    return st.button("🗑️ Clear conversation", key=key, width="stretch")
