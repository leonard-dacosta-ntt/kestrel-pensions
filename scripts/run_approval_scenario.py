"""The under-18 flow end to end, live: the member asks, the assistant raises ONE complete case, a colleague (a different
person) approves it on the real case-queue page, and the beneficiary appears. Needs the services and the model.

Usage: poetry run python scripts/run_approval_scenario.py
"""

from __future__ import annotations

import sys

import httpx
from run_scenarios import Member, converse
from streamlit.testing.v1 import AppTest

from ai_chat_2026_12.pension.agent import build_assistant, close_context, create_context
from ai_chat_2026_12.pension.knowledge import ensure_indexed, get_scheme_rag
from ai_chat_2026_12.ui.pension_state import clear_logs, get_logs

PENSION = "http://127.0.0.1:8001"
results: list[tuple[str, bool]] = []


def check(label: str, ok: bool) -> None:
    """Record and print one pass or fail check."""
    results.append((label, bool(ok)))
    print(f"   [{'PASS' if ok else 'FAIL'}] {label}")


def names() -> dict[str, int]:
    """The member's beneficiaries right now, as {name: share}."""
    r = httpx.get(f"{PENSION}/internal/nominations/M-001", timeout=5).json()
    return {n["name"]: n["share_percent"] for n in r["nominations"]}


httpx.post(f"{PENSION}/internal/reset", timeout=10)
httpx.post("http://127.0.0.1:8002/internal/reset", timeout=10)
clear_logs()
ensure_indexed()
logs = get_logs()

print("=== The member asks (two messages, the second completes the details) ===")
ctx = create_context("M-001", get_scheme_rag(), logs["audit"], logs["activity"], logs["cases"])
try:
    agent = build_assistant(ctx)
    member = Member()
    converse(
        agent, ctx, member, "I'd like to add my niece Milagro Taylor, born 14 March 2014, as a beneficiary with 5%."
    )
    converse(agent, ctx, member, "She is my niece. Keep Sam Morgan on 95%.")
    converse(agent, ctx, member, "What is the status of my request?")
finally:
    close_context(ctx)

cases = [c for c in logs["cases"].cases() if c["status"] != "superseded"]
check("exactly one live case is open for the member", len(cases) == 1 and cases[0]["status"] == "open")
case = cases[0] if cases else {}
check(
    "it carries the complete proposal (Sam 95%, Milagro 5%)",
    {n["name"]: n["share_percent"] for n in (case.get("payload") or {}).get("proposed", [])}
    == {"Sam Morgan": 95, "Milagro Taylor": 5},
)
check("nothing changed yet: Sam is still 100%", names() == {"Sam Morgan": 100})
check(
    "the assistant could report the status (list_my_requests used)",
    any(a["name"] == "list_my_requests" for a in logs["activity"].items()),
)

print("\n=== A colleague opens the real case-queue page ===")
page = AppTest.from_string(
    "from ai_chat_2026_12.ui import colleague_page\ncolleague_page.render()", default_timeout=60
).run()
assert not page.exception, [e.value for e in page.exception]
page.selectbox[0].set_value("Quinn Reviewer").run()
page.button(key=f"ack-{case['case_id']}").click().run()
check(
    "acknowledging keeps it open and changes nothing",
    logs["cases"].get(case["case_id"])["status"] == "acknowledged" and names() == {"Sam Morgan": 100},
)
page.text_input(key=f"note-{case['case_id']}").set_value("Guardian arrangements confirmed.").run()
page.button(key=f"approve-{case['case_id']}").click().run()
done = logs["cases"].get(case["case_id"])
check(
    "the case is approved by the colleague, with their name",
    done["status"] == "approved" and done["decided_by"] == "Quinn Reviewer",
)
check("Milagro is now on the member's beneficiary list", names() == {"Sam Morgan": 95, "Milagro Taylor": 5})
check(
    "the audit log records the colleague's action",
    {"case_acknowledged", "nomination_updated", "case_approved"} <= set(logs["audit"].actions()),
)

print("\n=== The member's page afterwards ===")
member_page = AppTest.from_string(
    "from ai_chat_2026_12.ui import pension_page\npension_page.render()", default_timeout=120
).run()
text = " ".join(m.value for m in member_page.markdown) + " ".join(c.value for c in member_page.caption)
check(
    "the member sees the approval and the colleague's note",
    "Approved and done" in text and "Guardian arrangements confirmed." in text,
)
check("the member's page lists Milagro Taylor", "Milagro Taylor" in str(member_page.table[0].value))

failed = sum(1 for _, ok in results if not ok)
print("\n" + ("ALL CHECKS PASSED" if not failed else f"{failed} CHECK(S) FAILED"))
sys.exit(1 if failed else 0)
