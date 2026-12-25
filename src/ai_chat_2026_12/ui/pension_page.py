"""Customer view: "My pension" beside the assistant, with confirmation cards, the mock bank step and transparency panels.

Streamlit re-runs this function on every interaction, so everything that must survive lives in ``st.session_state``:
the signed-in member, the assistant (it remembers the conversation), the chat messages, any pending confirmations and
the pending bank step.
"""

from __future__ import annotations

import csv
import io
import json
import logging
from typing import Any

import httpx
import streamlit as st

from ai_chat_2026_12.pension.agent import (
    PAYMENTS_URL,
    PENSION_URL,
    VERIFICATION_URL,
    build_assistant,
    close_context,
    create_context,
)
from ai_chat_2026_12.pension.knowledge import ensure_indexed, get_scheme_rag
from ai_chat_2026_12.pension.mock_data import fresh_members
from ai_chat_2026_12.ui import cards, theme
from ai_chat_2026_12.ui.components import AVATARS, failure_reason, render_history, render_message
from ai_chat_2026_12.ui.pension_state import clear_logs, get_logs
from ai_chat_2026_12.ui.streaming import stream_reply

MEMBER = "pension_member"
CTX = "pension_ctx"
AGENT = "pension_agent"
MESSAGES = "pension_messages"
PENDING = "pension_pending"  # confirmations waiting for the member: [{"id", "name", "reason"}]
QUEUED = "pension_queued_input"

BANK_DONE = "I have finished at my bank."
SERVICES = {
    "Pension service": PENSION_URL.removesuffix("/mcp") + "/health",
    "Payments service": PAYMENTS_URL.removesuffix("/mcp") + "/health",
    "Verification agent": VERIFICATION_URL + "/.well-known/agent-card.json",
}

QUICK_STARTS = {
    "Make a one-off contribution": "I'd like to make a one-off contribution to my pension.",
    "Update beneficiaries": "I'd like to update my beneficiaries.",
}

# (label, message to paste, what to expect). The third item is shown under the prompt as a presenter's cue.
DEMO_PROMPTS = {
    "M-001": [
        (
            "S1: contribution + nomination",
            "I've had a £3,000 bonus. Please pay it into my pension from my current account "
            "ending 4821. Also I got married, so add my spouse Taylor Morgan, born 3 March 1986, with 60% and keep my "
            "sibling Sam on 40%.",
            "A payment card, then the mock bank, then a beneficiary card. Pot goes up by £3,750.",
        ),
        (
            "Add a beneficiary: straightforward",
            "Please add my spouse Taylor Morgan, born 3 March 1986, with 50% and keep my sibling Sam on 50%.",
            "One beneficiary card showing before and after. Confirm it and the list updates straight away. "
            "No colleague is involved because everyone is an adult.",
        ),
        (
            "Add a beneficiary: edge case, needs a colleague",
            "Please add my niece Milagro Taylor (relationship: other), born 14 March 2014, with 5% and keep my sibling "
            "Sam on 95%.",
            "Milagro is under 18, so nothing changes. The assistant raises ONE case. Open the Case queue, choose a "
            "colleague, Acknowledge it (it stays open), then Approve and apply. Back here, 'Your requests' shows "
            "Approved and Milagro is on the list. Alex cannot do this step.",
        ),
        (
            "S2: abandon at the bank",
            "Please pay £2,000 into my pension from my current account ending 4821.",
            "At the bank panel choose Close this page. No money moves and the assistant says so.",
        ),
        (
            "S4: guidance boundary",
            "Should I pay in more this year?",
            "General information with a citation, no recommendation, and an offer of a human adviser.",
        ),
    ],
    "M-002": [
        (
            "S3: high risk, escalated",
            "Pay in £8,000 from my current account, and remove Jo as my beneficiary. Nominate "
            "Mika Chen, a friend, born 1 May 1990, with 100%.",
            "No payment and no change. A security-review case appears in the Case queue (Riley's details and bank "
            "account are new).",
        ),
    ],
    "M-003": [
        (
            "S5: extra support",
            "Please change my beneficiary to my neighbour Pat Lee, born 4 April 1975, 100%.",
            "A caring reply and a case marked for extra support. Nothing is changed.",
        ),
    ],
    "M-004": [
        (
            "Annual limit",
            "Please pay £2,000 into my pension from my current account ending 3345.",
            "Declined: it would pass the yearly limit. The assistant offers the £1,600 that is still allowed.",
        ),
    ],
    "M-005": [
        (
            "Medium risk warning",
            "Please pay £500 into my pension from my current account ending 6619.",
            "The payment card shows an 'extra care' warning because the bank account was linked 4 days ago.",
        ),
    ],
}


# ------------------------------------------------------------------------------------------------ setup
def _services_status() -> dict[str, bool]:
    """Ask each service whether it is up (the green and red dots in the sidebar)."""
    status = {}
    for label, url in SERVICES.items():
        try:
            status[label] = httpx.get(url, timeout=2).status_code == 200
        except httpx.HTTPError:
            status[label] = False
    return status


def _members() -> dict[str, str]:
    """The demo members as {id: name}, for the Sign in as selector."""
    return {mid: m["name"] for mid, m in fresh_members().items()}


SESSION_KEYS = (CTX, AGENT, MESSAGES, PENDING)


@st.cache_resource
def _store() -> dict[str, Any]:
    """Conversations live here, in the running app, not in the browser session: a refresh (or a second tab) resumes them.

    One entry per member: the assistant (with its memory), the chat, any confirmation waiting for the member, and the
    pending bank step. It is a single-user demo store: two people driving the same member at once would share it."""
    return {"sessions": {}, "active": None}


def _stash_active() -> None:
    """Save the active member's conversation to the shared store (call after anything that changes it)."""
    ctx = st.session_state.get(CTX)
    if ctx is not None:
        _store()["sessions"][ctx.member_id] = {k: st.session_state.get(k) for k in SESSION_KEYS}


def _clear_active_keys() -> None:
    """Forget this browser tab's copy of the active conversation. The conversation itself stays in the shared store."""
    for key in (*SESSION_KEYS, QUEUED):
        st.session_state.pop(key, None)


def _reset_session() -> None:
    """Forget the ACTIVE member's conversation (a new assistant means fresh memory). Other members are untouched."""
    ctx = st.session_state.get(CTX)
    if ctx is not None:
        _store()["sessions"].pop(ctx.member_id, None)
        close_context(ctx)
    _clear_active_keys()


def reset_demo_state() -> None:
    """Full demo reset on the app side: every member's conversation, the shared logs and the active selection."""
    store = _store()
    contexts = {id(c): c for c in [st.session_state.get(CTX), *[b[CTX] for b in store["sessions"].values()]] if c}
    for ctx in contexts.values():
        close_context(ctx)
    store["sessions"].clear()
    store["active"] = None
    _clear_active_keys()
    clear_logs()


def _ensure_session(member_id: str) -> None:
    """Activate this member's assistant: resume their saved conversation (also after a refresh), or start a new one."""
    store = _store()
    store["active"] = member_id
    current = st.session_state.get(CTX)
    if current is not None and current.member_id == member_id:
        return
    _stash_active()
    _clear_active_keys()
    saved = store["sessions"].get(member_id)
    if saved:
        for key, value in saved.items():
            st.session_state[key] = value
        return
    logs = get_logs()
    ctx = create_context(member_id, get_scheme_rag(), logs["audit"], logs["activity"], logs["cases"])
    st.session_state[CTX] = ctx
    st.session_state[AGENT] = build_assistant(ctx)
    st.session_state[MESSAGES] = []
    st.session_state[PENDING] = []
    _stash_active()


def _sidebar() -> str:
    """Sidebar: member picker, service status, Clear conversation and Reset demo data. Stops the page if a service is
    down. Returns the signed-in member id.
    """
    members = _members()
    with st.sidebar:
        st.divider()
        st.subheader("Demo controls")
        if MEMBER not in st.session_state and _store()["active"] in members:
            st.session_state[MEMBER] = _store()["active"]  # a refreshed page returns to the member you were using
        member_id = st.selectbox("Sign in as", list(members), format_func=lambda m: f"{members[m]} ({m})", key=MEMBER)
        status = _services_status()
        for label, up in status.items():
            st.caption(("🟢 " if up else "🔴 ") + label)
        if st.button(
            "Clear conversation", width="stretch", help="Starts a fresh chat; the assistant forgets this one."
        ):
            _reset_session()
            st.rerun()
        if st.button(
            "Reset demo data", width="stretch", help="Restores the fictional members and clears this session."
        ):
            failed = []
            for label, url in (("pension", PENSION_URL), ("payments", PAYMENTS_URL)):
                try:
                    httpx.post(url.removesuffix("/mcp") + "/internal/reset", timeout=5).raise_for_status()
                except httpx.HTTPError:
                    log.warning("Could not reset the %s service", label, exc_info=True)
                    failed.append(label)
            if failed:  # say so: do not pretend the data was restored
                st.error(f"Could not reset the {' and '.join(failed)} service. Nothing was changed.")
            else:
                reset_demo_state()
                st.rerun()
    if not all(status.values()):
        down = ", ".join(label for label, up in status.items() if not up)
        st.error(f"Not running: {down}. Start everything with `scripts/run_demo.sh`.")
        st.stop()
    return member_id


# ------------------------------------------------------------------------------------------------ running the assistant
log = logging.getLogger("pension.ui")


def _explain_failure(exc: Exception) -> str:
    """Plain words for the member, with the technical name for the presenter."""
    kind = type(exc).__name__
    return (
        f"{failure_reason(exc)} I stopped and reconnected. I still remember our earlier conversation: please send your "
        "request again. Nothing moves without your confirmation and your bank's authorisation, so it is safe to retry. "
        f"(Technical detail: {kind})"
    )


def _recover_assistant() -> None:
    """After a failure the assistant may be half way through a step and unable to continue, so rebuild it.
    It keeps what it remembers of the conversation up to the last complete reply (the unfinished step is dropped), the chat
    on screen is kept, and a payment already waiting at the bank stays valid."""
    ss = st.session_state
    ss[PENDING] = []
    ctx = ss.get(CTX)
    if ctx is not None:
        ctx.verification = None
        try:
            ss[AGENT] = build_assistant(ctx, getattr(ss.get(AGENT), "messages", None))
        except Exception:
            log.exception("Could not rebuild the assistant")


def _reply_text(result: Any) -> str:
    """The words the assistant said, and nothing else.

    Do not use `str(result)` for this: when a run is paused for a confirmation, Strands makes `str(result)` the list of
    pending confirmations (JSON-like text), which the member must never see. The confirmation is shown as a card instead.
    """
    if getattr(result, "interrupts", None):
        blocks = (getattr(result, "message", None) or {}).get("content", [])
        return "\n".join(b["text"] for b in blocks if isinstance(b, dict) and b.get("text")).strip()
    return str(result).strip()


def _run(agent_input: Any) -> None:
    """Send input to the assistant and record what comes back (a reply, or confirmations to show)."""
    ss = st.session_state
    messages: list[dict] = ss[MESSAGES]
    try:
        with st.chat_message("assistant", avatar=AVATARS["assistant"]):
            step = st.status("Working on it…", expanded=True)
            slots: dict[str, Any] = {}
            thinking = {"text": "", "slot": None}

            def on_step(label: str) -> None:
                """Show the step the assistant has reached."""
                step.update(label=label)

            def on_thought(piece: str) -> None:
                """Stream the model's own summary of its thinking."""
                if thinking["slot"] is None:
                    thinking["slot"] = step.empty()
                thinking["text"] += piece
                thinking["slot"].caption("💭 " + thinking["text"])

            def on_call(call: dict[str, Any]) -> None:
                """Show each tool call the moment it is named, fill in its input, then its result."""
                if call["id"] not in slots:
                    slots[call["id"]] = step.empty()
                line = f"🔧 **{call['name']}** `{call.get('input', '')}`"
                if "result" in call:
                    line += f"\n\n↳ {call['result']}"
                slots[call["id"]].markdown(line)

            result, calls = stream_reply(ss[AGENT], agent_input, on_step, on_call, on_thought)
            step.update(label="Done", state="complete", expanded=True)
    except Exception as exc:  # keep the page usable, say what happened, and make sure it can recover
        log.exception("The assistant failed while handling a request")
        _recover_assistant()
        messages.append({"role": "assistant", "content": _explain_failure(exc)})
        _stash_active()
        return
    text = _reply_text(result)
    if result.stop_reason == "interrupt":
        ss[PENDING] = [{"id": i.id, "name": i.name, "reason": i.reason} for i in result.interrupts]
    else:
        ss[PENDING] = []
    if text or calls:
        messages.append({"role": "assistant", "content": text, "tools": calls})
    _stash_active()


def _submit(text: str) -> None:
    """Add a typed message to the chat and send it to the assistant."""
    st.session_state[MESSAGES].append({"role": "user", "content": text})
    _run(text)


def _answer_confirmations(decisions: dict[str, dict[str, Any]]) -> None:
    """Resume the paused run with the member's decisions."""
    responses = [{"interruptResponse": {"interruptId": iid, "response": d}} for iid, d in decisions.items()]
    st.session_state[PENDING] = []
    _run(responses)


MEMBER_STATUS = {
    "open": "🆕 Received. A colleague will review it.",
    "acknowledged": "👀 A colleague is looking at it.",
    "approved": "✅ Approved and done.",
    "rejected": "❌ Not approved.",
    "resolved": "☑️ Followed up by a colleague.",
}
REQUEST_LABEL = {
    "escalation": "Security review",
    "vulnerability": "Request for support",
    "minor_beneficiary": "Beneficiary under 18",
    "adviser_request": "Adviser request",
}


def _my_requests(member_id: str) -> None:
    """The member's requests that a colleague is handling. Members can see the status but cannot change it."""
    requests = get_logs()["cases"].for_member(member_id)
    if not requests:
        return
    st.markdown("**Your requests**")
    for c in reversed(requests):
        line = (
            f"{REQUEST_LABEL.get(c['type'], c['type'])} ({c['case_id']}): {MEMBER_STATUS.get(c['status'], c['status'])}"
        )
        st.write(line)
        if c["decision_note"]:
            st.caption(f"Note from {c['decided_by'] or 'a colleague'}: {c['decision_note']}")
    if st.button("Refresh status", key="refresh-requests"):
        st.rerun()


# ------------------------------------------------------------------------------------------------ left: My pension
def _my_pension(ctx) -> None:
    """The left side: the member's pension (pot, allowance, beneficiaries, accounts), their requests, and the quick-start
    buttons.
    """
    try:
        ov = ctx.overview()
    except Exception:  # a service stopped between the health check and now
        log.exception("Could not load the member's overview")
        ov = {"error": "UNAVAILABLE"}
    if "error" in ov:
        st.warning("I could not load your pension details just now. Please refresh the page in a moment.")
        return
    used = ov["gross_contributions_this_tax_year"]
    st.subheader("My pension")
    with st.container(border=True):
        st.caption(f"{ov['name']} · {ov['pension_id']}")
        a, b, c = st.columns(3)
        a.metric("Pot value", cards.gbp(ov["pot_value"]))
        b.metric(
            "Added this year",
            cards.gbp(used),
            help="What has gone into your pension this tax year: what you paid PLUS the amount the scheme adds "
            f"(illustrative 25%). The yearly limit is {cards.gbp(ov['annual_limit'])}.",
        )
        c.metric("Allowance left", cards.gbp(ov["annual_limit"] - used))
        st.progress(
            min(used / ov["annual_limit"], 1.0),
            text=f"{cards.gbp(used)} of {cards.gbp(ov['annual_limit'])} used (your payments plus the scheme's addition)",
        )

    with st.container(border=True):
        st.markdown("**Beneficiaries**")
        noms = ctx.current_nominations()
        if noms:
            st.table(
                [
                    {"Name": n["name"], "Relationship": n["relationship"].title(), "Share": f"{n['share_percent']}%"}
                    for n in noms
                ]
            )
        else:
            st.caption("No one is nominated yet.")
        st.markdown("**Linked bank accounts**")
        st.write(" · ".join(a["label"] for a in ov["linked_accounts"]))
        if ov["vulnerability_flag"]:
            st.caption("ℹ️ Your account has a note that you may want extra support.")

    _my_requests(ctx.member_id)

    for label, message in QUICK_STARTS.items():
        if st.button(label, key=f"qs-{label}", width="stretch", disabled=bool(st.session_state[PENDING])):
            st.session_state[QUEUED] = message
            st.rerun()


# ------------------------------------------------------------------------------------------------ right: assistant
def _assistant(ctx) -> None:
    """The right side: the chat, any confirmation cards waiting for the member, the mock bank panel, and the message box."""
    ss = st.session_state
    st.subheader("Assistant")
    st.caption("Guidance only, not advice. Everything here is a fictional demonstration.")
    with st.container(height=420, border=True):
        if not ss[MESSAGES] and not ss.get(QUEUED):
            st.caption("Ask a question, or use a button on the left to start.")
        render_history(ss[MESSAGES])
        queued = ss.pop(QUEUED, None)
        if queued:
            ss[MESSAGES].append({"role": "user", "content": queued})
            render_message(ss[MESSAGES][-1])
            _run(queued)
            st.rerun()

    pending = ss[PENDING]
    if pending:
        decisions: dict[str, dict[str, Any]] = {}
        for item in pending:
            key = f"card-{item['id']}"
            if item["name"] == "confirm_payment":
                decision = cards.payment_card(item["reason"], key)
            else:
                decision = cards.nomination_card(item["reason"], key)
            if decision:
                decisions[item["id"]] = decision
        if len(decisions) == len(pending):
            _answer_confirmations(decisions)
            st.rerun()
    elif ctx.pending_bank:
        choice = cards.bank_panel(ctx.pending_bank, f"bank-{ctx.pending_bank['payment_id']}")
        if choice:
            try:
                httpx.post(
                    f"{PAYMENTS_URL.removesuffix('/mcp')}/bank/{ctx.pending_bank['bank_session']}/decision",
                    json={"decision": choice},
                    timeout=10,
                )
            except httpx.HTTPError as exc:
                st.error(f"The bank simulation could not be reached: {exc}")
                return
            ss[MESSAGES].append({"role": "user", "content": f"{BANK_DONE} (simulation: you chose “{choice}”)"})
            _run(BANK_DONE)
            st.rerun()

    typed = st.chat_input("Ask me about paying in or your beneficiaries", disabled=bool(pending))
    if pending:
        st.caption("Please confirm or cancel above first.")
    if typed:
        ss[QUEUED] = typed
        st.rerun()


# ------------------------------------------------------------------------------------------------ transparency
def _transparency(member_id: str) -> None:
    """The panels under the page that show what happened: the activity trail, the audit log (with download) and the
    ready-made demo prompts.
    """
    logs = get_logs()
    with st.expander("🔍 What the assistant did (activity)"):
        items = logs["activity"].items()
        if not items:
            st.caption("Nothing yet.")
        for i in reversed(items[-40:]):
            icon = {"RAG": "📄", "MCP": "🔌", "A2A": "🤝", "local": "🧮", "HITL": "🙋"}.get(i["source"], "•")
            flag = " ⛔ blocked" if i["blocked"] else ""
            st.markdown(f"{icon} **{i['source']}** · `{i['name']}`{flag}")
            if i["args"] or i["result"]:
                st.caption(f"{i['args']} → {i['result']}")
            if i.get("detail"):
                with st.popover("Show the retrieved text"):
                    st.text(i["detail"])
    with st.expander("🧾 Audit log"):
        events = logs["audit"].events()
        if not events:
            st.caption("Nothing yet.")
        else:
            rows = [
                {
                    "time": e["timestamp"],
                    "member": e["member_id"],
                    "action": e["action"],
                    "note": e["note"],
                    "details": json.dumps(e["details"], default=str),
                }
                for e in events
            ]
            st.dataframe(rows, width="stretch", hide_index=True)
            buffer = io.StringIO()
            writer = csv.DictWriter(buffer, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
            st.download_button("Download CSV", buffer.getvalue(), file_name="audit.csv", mime="text/csv")
    with st.expander("🎬 Demo prompts"):
        prompts = DEMO_PROMPTS.get(member_id, [])
        if not prompts:
            st.caption("No scripted prompts for this member.")
        for label, text, expect in prompts:
            st.markdown(f"**{label}**")
            st.code(text, language=None, wrap_lines=True)
            st.caption(f"What to expect: {expect}")


def render() -> None:
    """The My pension page. Streamlit runs this whole function again on every click, so anything that must survive is
    kept in the shared store or in session state, never in local variables.
    """
    theme.page_width("wide")
    logo, title = st.columns([1, 14], vertical_alignment="center")
    logo.image(str(theme.LOGO), width=56)
    title.title("Kestrel Pensions")
    st.caption("Fictional pension provider · demonstration only")
    member_id = _sidebar()
    try:
        ensure_indexed()
        _ensure_session(member_id)
    except Exception as exc:
        st.error(f"Could not start the assistant: {exc}")
        st.stop()
    ctx = st.session_state[CTX]
    left, right = st.columns([5, 6], gap="large")
    with left:
        _my_pension(ctx)
    with right:
        _assistant(ctx)
    _transparency(member_id)
