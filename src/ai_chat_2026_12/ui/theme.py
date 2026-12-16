"""Look and feel, applied once for every page."""

from pathlib import Path

import streamlit as st

LOGO = Path(__file__).parent / "assets" / "kestrel.svg"  # the Kestrel Pensions logo (fictional)

CSS = """
<style>
#MainMenu, footer {visibility: hidden;}
.block-container {padding-top: 2rem;}
.hero {text-align: center; padding: 2.5rem 0 1rem;}
.hero h1 {
    font-size: 2.6rem; font-weight: 800; margin-bottom: .2rem;
    background: linear-gradient(90deg, #6366f1, #ec4899);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
}
.hero p {opacity: .65; font-size: 1.05rem;}
[data-testid="stChatMessage"] {
    border-radius: 16px; padding: 1rem 1.2rem; margin-bottom: .6rem;
    border: 1px solid rgba(128, 128, 128, .18);
    background: rgba(128, 128, 128, .06);
}
[data-testid="stChatInput"] {border-radius: 24px;}
div.stButton > button {
    border-radius: 14px; border: 1px solid rgba(99, 102, 241, .45);
    transition: all .15s ease;
}
div.stButton > button:hover {
    border-color: #ec4899; color: #ec4899; transform: translateY(-1px);
}
[data-testid="stMetricValue"] {font-size: 1.6rem; white-space: normal; overflow: visible; text-overflow: clip;}
[data-testid="stMetricLabel"] {opacity: .75;}
[data-testid="stVerticalBlockBorderWrapper"] {border-radius: 14px;}
.menu-badge {display: inline-block; min-width: 24px; padding: 2px 9px; border-radius: 999px; background: #DC2626; color: #FFFFFF; font-size: 14px; font-weight: 700; line-height: 20px; text-align: center;}
</style>
"""


def inject_theme() -> None:
    """Apply the shared look (colours, rounded cards, buttons) to the current page."""
    st.markdown(CSS, unsafe_allow_html=True)


def page_width(kind: str) -> None:
    """Choose the content width for the current page: 'narrow' for chat-style pages, 'wide' for dashboards."""
    width = "760px" if kind == "narrow" else "1320px"
    st.markdown(f"<style>.block-container {{max-width: {width}; padding-top: 2rem;}}</style>", unsafe_allow_html=True)


def hero(title: str, subtitle: str) -> None:
    """A large centred heading with a subtitle, for the empty-chat state."""
    st.markdown(
        f'<div class="hero"><h1>{title}</h1><p>{subtitle}</p></div>',
        unsafe_allow_html=True,
    )
