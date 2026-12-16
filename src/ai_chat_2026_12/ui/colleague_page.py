"""Colleague view: cases the assistant handed to a person (security reviews, extra support, beneficiaries under 18,
adviser requests). Colleagues are separate people from members: pick who you are, then acknowledge or decide.

Approving a "beneficiary under 18" case APPLIES the member's proposed nominations (through a route that is not an agent
tool); every action is recorded in the audit log with the colleague's name.
"""

from __future__ import annotations

from typing import Any

import httpx
import streamlit as st

from ai_chat_2026_12.pension.agent import PENSION_URL
from ai_chat_2026_12.ui import theme
from ai_chat_2026_12.ui.pension_state import STAFF, get_logs

LABELS = {
    "escalation": "Security review",
    "vulnerability": "Extra support",
    "minor_beneficiary": "Beneficiary under 18",
    "adviser_request": "Adviser request",
}
STATUS_ICON = {
    "open": "🆕",
    "acknowledged": "👀",
    "approved": "✅",
    "rejected": "❌",
    "resolved": "☑️",
    "superseded": "↩️",
}
STAFF_KEY = "colleague_name"


def _pension_base() -> str:
    """The pension service's base web address (the MCP address without its /mcp part)."""
    return PENSION_URL.removesuffix("/mcp")


def _table(rows: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Rows for st.table, with a placeholder row when nobody is nominated."""
    return [
        {
            "Name": r["name"],
            "Relationship": r["relationship"].title(),
            "Born": r["date_of_birth"],
            "Share": f"{r['share_percent']}%",
        }
        for r in rows
    ] or [{"Name": "None nominated", "Relationship": "", "Born": "", "Share": ""}]


def _live_nominations(member_id: str) -> list[dict[str, Any]] | None:
    """The member's beneficiaries right now, so the colleague sees the real 'before'. None if the service is down."""
    try:
        return httpx.get(f"{_pension_base()}/internal/nominations/{member_id}", timeout=5).json().get("nominations", [])
    except httpx.HTTPError, ValueError:
        return None


def _approve(case: dict[str, Any], colleague: str, note: str) -> None:
    """Approve and apply an under-18 case: ask the pension service to apply the member's proposal, and only if that
    works mark the case approved and write the audit entries. If it is refused (for example the member's list
    changed meanwhile) the case stays open and the colleague sees why.
    """
    logs = get_logs()
    payload = case["payload"]
    try:
        response = httpx.post(
            f"{_pension_base()}/internal/apply-reviewed-nominations",
            json={
                "member_id": case["member_id"],
                "nominations": payload["proposed"],
                "expected_before": payload["before"],
                "reviewer": colleague,
            },
            timeout=10,
        ).json()
    except (httpx.HTTPError, ValueError) as exc:
        st.error(f"The pension service could not be reached: {exc}")
        return
    if response.get("status") != "updated":
        problem = response.get("message") or " ".join(response.get("errors", [])) or "The change was not applied."
        st.error(f"Not applied: {problem}")
        return
    if not logs["cases"].decide(case["case_id"], "approved", colleague, note):
        st.error("This case can no longer be decided by you.")
        return
    logs["audit"].add(
        case["member_id"],
        "nomination_updated",
        note=f"approved by {colleague}",
        case_id=case["case_id"],
        reviewed_by=colleague,
        after=response.get("nominations"),
    )
    logs["audit"].add(case["member_id"], "case_approved", note=note, case_id=case["case_id"], reviewed_by=colleague)
    st.rerun()


def _decide(case: dict[str, Any], status: str, colleague: str, note: str) -> None:
    """Record a colleague's decision (reject or resolve) on a case, with an audit entry. Refused if the colleague is the
    member who raised the case.
    """
    logs = get_logs()
    if logs["cases"].decide(case["case_id"], status, colleague, note):
        logs["audit"].add(
            case["member_id"], f"case_{status}", note=note, case_id=case["case_id"], reviewed_by=colleague
        )
        st.rerun()
    else:
        st.error("This case can no longer be decided by you.")


def _case_card(case: dict[str, Any], colleague: str) -> None:
    """One case: its details, the proposed change beside the current list when there is one, and the actions that
    are allowed (acknowledge, approve and apply, reject, or mark resolved).
    """
    logs = get_logs()
    status = case["status"]
    title = (
        f"{STATUS_ICON.get(status, '•')} {case['case_id']} · {LABELS.get(case['type'], case['type'])} · "
        f"{case['member_name']} · {status}"
    )
    waiting = status in ("open", "acknowledged")
    with st.expander(title, expanded=waiting):
        st.write(f"**Reason:** {case['reason']}")
        st.write(f"**Request:** {case['summary']}")
        if case["vulnerability"]:
            st.warning("This member may need extra support: contact them with care, and do not rush them.")
        if case["factors"]:
            st.write("**Signals:** " + "; ".join(case["factors"]))
        st.caption(f"Created {case['created']} · member {case['member_id']}")
        if case["decided_by"]:
            verb = "Looked at" if status == "acknowledged" else status.title()
            st.caption(f"{verb} by {case['decided_by']}" + (f" · {case['decided_at']}" if case["decided_at"] else ""))
        if case["decision_note"]:
            st.caption(f"Note: {case['decision_note']}")

        payload = case.get("payload")
        if payload and waiting:
            now = _live_nominations(case["member_id"])
            left, right = st.columns(2)
            left.markdown("**Current beneficiaries**")
            left.table(_table(now if now is not None else payload["before"]))
            right.markdown("**If you approve**")
            right.table(_table(payload["proposed"]))
            st.caption("Approving applies the member's proposed list. Check trust or guardian arrangements first.")

        if not waiting:
            return
        note = st.text_input("Note for the member (optional)", key=f"note-{case['case_id']}")
        cols = st.columns(3)
        if status == "open" and cols[0].button("Acknowledge", key=f"ack-{case['case_id']}"):
            if logs["cases"].acknowledge(case["case_id"], by=colleague):
                logs["audit"].add(
                    case["member_id"], "case_acknowledged", case_id=case["case_id"], reviewed_by=colleague
                )
                st.rerun()
            st.error("You cannot acknowledge this case.")
        if payload:
            if cols[1].button("Approve and apply", key=f"approve-{case['case_id']}", type="primary"):
                _approve(case, colleague, note)
            if cols[2].button("Reject", key=f"reject-{case['case_id']}"):
                _decide(case, "rejected", colleague, note or "Not approved.")
        elif cols[1].button("Mark resolved", key=f"resolve-{case['case_id']}", type="primary"):
            _decide(case, "resolved", colleague, note or "A colleague has followed this up.")


def render() -> None:
    """The Case queue page for colleagues: pick who you are, then handle the cases the assistant handed over."""
    theme.page_width("wide")
    st.title("🧑‍💼 Colleague case queue")
    st.caption("Requests the assistant handed to a person. Fictional demo data. Members cannot handle their own cases.")
    with st.sidebar:
        st.divider()
        colleague = st.selectbox("Signed in as colleague", STAFF, key=STAFF_KEY)
    cases = get_logs()["cases"].cases()
    if not cases:
        st.info("No cases yet. Run the high-risk or under-18 scenario from the My pension page.")
        return
    waiting = [c for c in cases if c["status"] in ("open", "acknowledged")]
    a, b = st.columns(2)
    a.metric("Waiting for a decision", len(waiting))
    b.metric("Decided", sum(1 for c in cases if c["status"] in ("approved", "rejected", "resolved")))
    for case in reversed(cases):
        _case_card(case, colleague)
