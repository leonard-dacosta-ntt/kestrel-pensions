"""UI pieces used by more than one page."""

from __future__ import annotations

import streamlit as st


def failure_reason(exc: Exception) -> str:
    """Plain words for why a call to the AI service failed. The technical name is added by the caller, so a person can
    read the message and a presenter can still see what happened."""
    kind = type(exc).__name__
    if "timeout" in kind.lower() or "timed out" in str(exc).lower():
        return "The AI service did not answer in time."
    if "connection" in kind.lower():
        return "I could not reach the AI service."
    return "Something went wrong on my side."


def explain_failure(exc: Exception) -> str:
    """The message shown on the Chat and RAG pages when a model call fails."""
    return f"{failure_reason(exc)} Please try again. (Technical detail: {type(exc).__name__})"


AVATARS = {"user": "🧑‍💻", "assistant": "✨"}


def render_message(message: dict, expand_tools: bool = False) -> None:
    """Draw one chat message; assistant messages may carry retrieved `chunks` and the tool calls they made.

    `expand_tools` keeps the tool-call list open (used for the latest reply, so it does not collapse after a run).
    """
    with st.chat_message(message["role"], avatar=AVATARS[message["role"]]):
        tools = message.get("tools")
        if tools:
            with st.expander(f"🔧 {len(tools)} tool call{'s' if len(tools) != 1 else ''}", expanded=expand_tools):
                for call in tools:
                    st.markdown(f"**{call.get('name')}** `{call.get('input', '')}`")
                    if call.get("result"):
                        st.caption(f"↳ {call['result']}")
        if message["content"]:
            st.markdown(message["content"])
        if message.get("chunks"):
            with st.expander("Retrieved chunks for this question"):
                st.text(message["chunks"])


def render_history(messages: list[dict]) -> None:
    """Draw every message of a conversation."""
    for i, message in enumerate(messages):
        render_message(message, expand_tools=i == len(messages) - 1)


def clear_button(key: str) -> bool:
    """Sidebar 'clear' button; True when it was clicked."""
    return st.button("🗑️ Clear conversation", key=key, width="stretch")
