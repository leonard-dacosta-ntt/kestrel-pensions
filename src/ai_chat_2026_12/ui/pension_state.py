"""State shared by the pension pages.

The audit log, activity trail and case queue are shared by EVERY browser session of the running app (like the services'
data), so a colleague in another browser or tab sees the cases that members raise. They are cleared by "Reset demo data".
"""

from __future__ import annotations

import streamlit as st

from ai_chat_2026_12.pension.audit import ActivityLog, AuditLog, CaseQueue

# Fictional colleagues. None of these is a member, and a case can never be handled by the member who raised it.
STAFF = ("Drew Reviewer", "Quinn Reviewer")


@st.cache_resource
def _shared_logs() -> dict[str, AuditLog | ActivityLog | CaseQueue]:
    """The audit log, activity trail and case queue. `st.cache_resource` makes them ONE shared object for every browser
    session of the running app.
    """
    return {"audit": AuditLog(), "activity": ActivityLog(), "cases": CaseQueue()}


def get_logs() -> dict[str, AuditLog | ActivityLog | CaseQueue]:
    """The shared logs (see `_shared_logs`)."""
    return _shared_logs()


def clear_logs() -> None:
    """Empty all the shared logs (Reset demo data)."""
    for log in _shared_logs().values():
        log.clear()
