"""The sidebar menu, drawn by us so a menu item can carry a live badge.

Streamlit's built-in menu can only show fixed titles, so `app.py` hides it (`st.navigation(position="hidden")`) and this
module draws the same links with `st.page_link`. The links sit inside a *fragment* that re-runs on a timer: only the menu
refreshes, so a new case appears as a badge within a few seconds, without restarting the page the member is using.
Streamlit does not interrupt a running page for a fragment's timer, so a reply that is being written is never cut off.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import streamlit as st

# How often the menu looks for new cases. Cheap: it only reads a number from memory.
REFRESH_SECONDS = 3
# A badge shows "9+" above this, so it stays small.
MAX_SHOWN = 9


def badge_html(count: int, noun: str = "unread") -> str:
    """The red pill for a menu item, or an empty string when there is nothing to show.

    The numbers are also in `title` and `aria-label`, so a screen reader says "3 unread" and not just "3".
    """
    if count <= 0:
        return ""
    shown = f"{MAX_SHOWN}+" if count > MAX_SHOWN else str(count)
    text = f"{count} {noun}"
    return f'<span class="menu-badge" title="{text}" aria-label="{text}">{shown}</span>'


def render_menu(pages: Sequence[st.Page], badges: dict[str, Callable[[], int]] | None = None) -> None:
    """Draw the menu in the sidebar. `badges` maps a page's url_path to a function returning its current count."""
    with st.sidebar:
        _menu(list(pages), badges or {})


@st.fragment(run_every=REFRESH_SECONDS)
def _menu(pages: list[st.Page], badges: dict[str, Callable[[], int]]) -> None:
    """One row per page: the link, plus a badge when that page has a count. Re-runs every few seconds on its own."""
    for page in pages:
        count_of = badges.get(page.url_path)
        count = count_of() if count_of else 0
        if count_of is None:
            st.page_link(page)
            continue
        link, badge = st.columns([5, 1], vertical_alignment="center", gap="small")
        link.page_link(page)
        badge.markdown(badge_html(count), unsafe_allow_html=True)
