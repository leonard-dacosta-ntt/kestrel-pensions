"""Entry point: `streamlit run app.py`. Wiring only; the code lives in src/ai_chat_2026_12."""

import streamlit as st

from ai_chat_2026_12.config import ConfigError, get_settings
from ai_chat_2026_12.ui import chat_page, colleague_page, pension_page, rag_page
from ai_chat_2026_12.ui.menu import render_menu
from ai_chat_2026_12.ui.pension_state import get_logs
from ai_chat_2026_12.ui.theme import LOGO, inject_theme

st.set_page_config(page_title="AI Chat", page_icon="✨", layout="wide")
inject_theme()
st.logo(str(LOGO), size="large")

try:
    get_settings()
except ConfigError as e:
    st.error(f"{e}. Copy `.env.example` to `.env` and fill it in.")
    st.stop()

pages = [
    st.Page(pension_page.render, title="My pension", icon="🏦", url_path="pension", default=True),
    st.Page(colleague_page.render, title="Case queue", icon="🧑‍💼", url_path="cases"),
    st.Page(chat_page.render, title="Chat", icon="💬", url_path="chat"),
    st.Page(rag_page.render, title="Agentic RAG", icon="📄", url_path="rag"),
]

# Streamlit's own menu is hidden so that we can draw ours: the Case queue item carries a live badge with the number of
# unread cases (see ui/menu.py). The pages still route exactly as before.
current = st.navigation(pages, position="hidden")
render_menu(pages, badges={"cases": lambda: get_logs()["cases"].unread_count()})
current.run()
