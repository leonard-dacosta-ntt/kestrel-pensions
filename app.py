"""Entry point: `streamlit run app.py`. Wiring only; the code lives in src/ai_chat_2026_12."""

import streamlit as st

from ai_chat_2026_12.config import ConfigError, get_settings
from ai_chat_2026_12.ui import chat_page, colleague_page, pension_page, rag_page
from ai_chat_2026_12.ui.theme import inject_theme

st.set_page_config(page_title="AI Chat", page_icon="✨", layout="wide")
inject_theme()

try:
    get_settings()
except ConfigError as e:
    st.error(f"{e}. Copy `.env.example` to `.env` and fill it in.")
    st.stop()

st.navigation(
    [
        st.Page(pension_page.render, title="My pension", icon="🏦", url_path="pension", default=True),
        st.Page(colleague_page.render, title="Case queue", icon="🧑‍💼", url_path="cases"),
        st.Page(chat_page.render, title="Chat", icon="💬", url_path="chat"),
        st.Page(rag_page.render, title="Agentic RAG", icon="📄", url_path="rag"),
    ]
).run()
