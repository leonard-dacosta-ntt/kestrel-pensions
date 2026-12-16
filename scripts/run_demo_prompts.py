"""Run the two beneficiary demo prompts exactly as shown in the app and check each does what its 'what to expect' says.

Usage: poetry run python scripts/run_demo_prompts.py   (needs the services and the model)
"""

from __future__ import annotations

import sys

import httpx
from run_scenarios import Member, converse
from streamlit.testing.v1 import AppTest

from ai_chat_2026_12.pension.agent import build_assistant, close_context, create_context
from ai_chat_2026_12.pension.knowledge import ensure_indexed, get_scheme_rag
from ai_chat_2026_12.ui.pension_page import DEMO_PROMPTS
from ai_chat_2026_12.ui.pension_state import clear_logs, get_logs

PENSION = "http://127.0.0.1:8001"
PROMPTS = {label: text for label, text, _ in DEMO_PROMPTS["M-001"]}
results: list[tuple[str, bool]] = []


def check(label: str, ok: bool) -> None:
    """Record and print one pass or fail check."""
    results.append((label, bool(ok)))
    print(f"   [{'PASS' if ok else 'FAIL'}] {label}")


def names() -> dict[str, int]:
    """The member's beneficiaries right now, as {name: share}."""
    return {
        n["name"]: n["share_percent"]
        for n in httpx.get(f"{PENSION}/internal/nominations/M-001", timeout=5).json()["nominations"]
    }


def fresh() -> dict:
    """Reset both services and the shared logs, and return the logs."""
    httpx.post(f"{PENSION}/internal/reset", timeout=10)
    httpx.post("http://127.0.0.1:8002/internal/reset", timeout=10)
    clear_logs()
    return get_logs()


def run(prompt: str, member: Member, logs: dict):
    """Send one prompt through the real assistant, as the signed-in member, answering any cards as `member` would."""
    ctx = create_context("M-001", get_scheme_rag(), logs["audit"], logs["activity"], logs["cases"])
    try:
        converse(build_assistant(ctx), ctx, member, prompt)
    finally:
        close_context(ctx)


ensure_indexed()

print("=== Straightforward: add a beneficiary ===")
logs = fresh()
member = Member()
run(PROMPTS["Add a beneficiary: straightforward"], member, logs)
cards = [reason for name, reason in member.cards if name == "confirm_nomination"]
check("one beneficiary confirmation card was shown", len(cards) == 1)
check(
    "the card shows Sam 100% before and Taylor 50% + Sam 50% after",
    bool(cards)
    and [(n["name"], n["share_percent"]) for n in cards[0]["after"]] == [("Taylor Morgan", 50), ("Sam Morgan", 50)]
    and cards[0]["before"][0]["share_percent"] == 100,
)
check("after confirming, the list is updated straight away", names() == {"Taylor Morgan": 50, "Sam Morgan": 50})
check("no colleague case was needed", logs["cases"].cases() == [])

print("\n=== Edge case: needs a colleague ===")
logs = fresh()
member = Member()
run(PROMPTS["Add a beneficiary: edge case, needs a colleague"], member, logs)
live = [c for c in logs["cases"].cases() if c["status"] != "superseded"]
check("no confirmation card (nothing to approve yet)", not [1 for n, _ in member.cards if n == "confirm_nomination"])
check("nothing changed: Sam is still 100%", names() == {"Sam Morgan": 100})
check(
    "exactly one case was raised, with the complete proposal",
    len(live) == 1
    and live[0]["type"] == "minor_beneficiary"
    and {n["name"]: n["share_percent"] for n in live[0]["payload"]["proposed"]}
    == {"Sam Morgan": 95, "Milagro Taylor": 5},
)

page = AppTest.from_string(
    "from ai_chat_2026_12.ui import colleague_page\ncolleague_page.render()", default_timeout=60
).run()
case_id = live[0]["case_id"]
page.button(key=f"ack-{case_id}").click().run()
check(
    "a colleague acknowledges it: it stays open and nothing changes",
    logs["cases"].get(case_id)["status"] == "acknowledged" and names() == {"Sam Morgan": 100},
)
page.button(key=f"approve-{case_id}").click().run()
check(
    "a colleague approves it and Milagro is added",
    logs["cases"].get(case_id)["status"] == "approved" and names() == {"Sam Morgan": 95, "Milagro Taylor": 5},
)

failed = sum(1 for _, ok in results if not ok)
print("\n" + ("ALL CHECKS PASSED" if not failed else f"{failed} CHECK(S) FAILED"))
httpx.post(f"{PENSION}/internal/reset", timeout=10)  # leave clean demo data behind
httpx.post("http://127.0.0.1:8002/internal/reset", timeout=10)
sys.exit(1 if failed else 0)
