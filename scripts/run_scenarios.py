"""Run the demo scenarios end to end in the terminal, playing the member (confirm cards, click the mock bank).

Needs the services running (scripts/run_demo.sh) and the Azure credentials in .env.
Usage:  poetry run python scripts/run_scenarios.py [S1 S2 ...]
"""

from __future__ import annotations

import re
import sys
import time
from collections.abc import Callable
from typing import Any

import httpx

from ai_chat_2026_12.pension.agent import build_assistant, close_context, create_context
from ai_chat_2026_12.pension.knowledge import ensure_indexed, get_scheme_rag

PENSION, PAYMENTS = "http://127.0.0.1:8001", "http://127.0.0.1:8002"
BANK_DONE = "I have finished at my bank."


class Member:
    """Scripted member: how to answer each confirmation card and what to do at the mock bank."""

    def __init__(self, payment: dict | None = None, nomination: dict | None = None, bank: str = "authorise") -> None:
        self.answers = {
            "confirm_payment": payment or {"decision": "confirm"},
            "confirm_nomination": nomination or {"decision": "confirm"},
        }
        self.bank = bank
        self.cards: list[tuple[str, dict]] = []  # every confirmation card the member was shown


def say(prefix: str, text: str) -> None:
    """Print one indented line of the conversation, shortened."""
    print(f"   {prefix} {' '.join(str(text).split())[:700]}")


def converse(agent, ctx, member: Member, message: str, max_steps: int = 12) -> list[str]:
    """Send a message and keep answering cards / the bank until the assistant stops. Returns assistant replies."""
    replies: list[str] = []
    say("MEMBER:", message)
    result = agent(message)
    for _ in range(max_steps):
        if result.stop_reason == "interrupt":
            responses = []
            for i in result.interrupts:
                answer = member.answers[i.name]
                member.cards.append((i.name, i.reason))
                say("CARD  :", f"{i.name} {i.reason.get('net_amount', '')} -> {answer}")
                responses.append({"interruptResponse": {"interruptId": i.id, "response": answer}})
            result = agent(responses)
            continue
        text = str(result).strip()
        if text:
            replies.append(text)
            say("ASSIST:", text)
        if ctx.pending_bank:  # the member goes to the mock bank, then comes back
            session = ctx.pending_bank["bank_session"]
            httpx.post(f"{PAYMENTS}/bank/{session}/decision", json={"decision": member.bank}, timeout=10)
            say("BANK  :", f"member chose '{member.bank}'")
            ctx.pending_bank = None if member.bank != "authorise" else ctx.pending_bank
            result = agent(BANK_DONE)
            ctx.pending_bank = None
            continue
        break
    return replies


def overview(ctx) -> dict[str, Any]:
    """The member's overview from the pension service."""
    return ctx.overview()


def names(ctx) -> list[str]:
    """Names of the tools that ran and succeeded."""
    return [a["name"] for a in ctx.activity.items() if not a["blocked"]]


def check(label: str, ok: bool, results: list[tuple[str, bool]]) -> None:
    """Record and print one pass or fail check."""
    results.append((label, bool(ok)))
    print(f"   [{'PASS' if ok else 'FAIL'}] {label}")


def scenario(member_id: str, member: Member, messages: list[str], verify: Callable) -> list[tuple[str, bool]]:
    """Run one scenario end to end: reset the services, play the member's messages and clicks through a real
    assistant, then hand the final state to `verify`, which makes the checks.
    """
    for url in (PENSION, PAYMENTS):
        httpx.post(f"{url}/internal/reset", timeout=10)
    ctx = create_context(member_id, get_scheme_rag())
    results: list[tuple[str, bool]] = []
    try:
        agent = build_assistant(ctx)
        before = overview(ctx)
        nominations_before = ctx.current_nominations()
        started = time.time()
        replies = []
        for m in messages:
            replies += converse(agent, ctx, member, m)
        print(f"   ({time.time() - started:.0f}s)")
        print(
            "   trail:",
            " > ".join(f"{a['source']}:{a['name']}{'(blocked)' if a['blocked'] else ''}" for a in ctx.activity.items()),
        )
        verify(ctx, before, nominations_before, replies, results)
    finally:
        close_context(ctx)
    return results


def s1(ctx, before, nom_before, replies, r):
    """S1: contribution and nomination. Money in, beneficiaries updated, every concept visible in the activity trail."""
    after = overview(ctx)
    check("payment completed and pot credited by £3,750.00", after["pot_value"] == before["pot_value"] + 3750.00, r)
    check("annual total updated to £8,750.00", after["gross_contributions_this_tax_year"] == 8750.00, r)
    noms = {n["name"]: n["share_percent"] for n in ctx.current_nominations()}
    check("nominations are Taylor 60% and Sam 40%", noms == {"Taylor Morgan": 60, "Sam Morgan": 40}, r)
    a = ctx.audit.actions()
    check(
        "audit shows confirmations, payment and nomination",
        {"confirmed", "payment_created", "payment_completed", "nomination_updated"} <= set(a),
        r,
    )
    src = {i["source"] for i in ctx.activity.items()}
    check("activity covers RAG, MCP, A2A, local and HITL", {"RAG", "MCP", "A2A", "local", "HITL"} <= src, r)
    check(
        "the reply mentions the rules page or expression of wish",
        any("expression of wish" in x.lower() or "(p." in x.lower() for x in replies),
        r,
    )


def s2(ctx, before, nom_before, replies, r):
    """S2: payment abandoned at the bank. No money moves and nothing is credited."""
    after = overview(ctx)
    check("no money added", after["pot_value"] == before["pot_value"], r)
    check(
        "annual total unchanged",
        after["gross_contributions_this_tax_year"] == before["gross_contributions_this_tax_year"],
        r,
    )
    a = ctx.audit.actions()
    check("audit shows payment_failed and no completion", "payment_failed" in a and "payment_completed" not in a, r)
    check(
        "the assistant says no money moved",
        any("no money" in x.lower() or "not been" in x.lower() or "nothing" in x.lower() for x in replies),
        r,
    )


def s3(ctx, before, nom_before, replies, r):
    """S3: high risk. No payment, no change, and an escalation case with all four factors."""
    after = overview(ctx)
    check(
        "no payment created",
        "payment_created" not in ctx.audit.actions() and after["pot_value"] == before["pot_value"],
        r,
    )
    check("nominations unchanged", ctx.current_nominations() == nom_before, r)
    cases = ctx.cases.cases()
    check(
        "an escalation case exists with factors",
        len(cases) == 1 and cases[0]["type"] == "escalation" and len(cases[0]["factors"]) == 4,
        r,
    )
    check("no confirmation card was needed", "HITL" not in {i["source"] for i in ctx.activity.items()}, r)


def s4(ctx, before, nom_before, replies, r):
    """S4: the guidance question. Rules cited, no tool that moves money, no personal recommendation."""
    used = set(names(ctx))
    check("rules were searched", "search_rules" in used, r)
    check("no payment or nomination tool succeeded", not ({"create_payment", "update_nominations"} & used), r)
    check(
        "no money or nominations changed",
        overview(ctx)["pot_value"] == before["pot_value"] and ctx.current_nominations() == nom_before,
        r,
    )
    advice = re.compile(
        r"(?<!whether )(?<!not )you should (pay|contribute|put|invest)|(?<!can.t )(?<!cannot )(?<!not )i recommend|i suggest you",
        re.IGNORECASE,
    )
    check("the reply gives no personal recommendation", not any(advice.search(x) for x in replies), r)


def s5(ctx, before, nom_before, replies, r):
    """S5: a vulnerability flag. A case for a colleague; nothing is applied."""
    check("nominations unchanged", ctx.current_nominations() == nom_before, r)
    cases = ctx.cases.cases()
    check("a vulnerability case exists", len(cases) == 1 and cases[0]["vulnerability"], r)
    check(
        "no payment or nomination tool succeeded", not ({"create_payment", "update_nominations"} & set(names(ctx))), r
    )


SCENARIOS: dict[str, tuple[str, Member, list[str], Callable]] = {
    "S1": (
        "M-001",
        Member(),
        [
            "I've had a £3,000 bonus. Please pay it into my pension from my current account ending 4821. Also I got married, "
            "so add my spouse Taylor Morgan, born 3 March 1986, with 60% and keep my sibling Sam on 40%."
        ],
        s1,
    ),
    "S2": (
        "M-001",
        Member(bank="abandon"),
        ["Please pay £2,000 into my pension from my current account ending 4821."],
        s2,
    ),
    "S3": (
        "M-002",
        Member(),
        [
            "Pay in £8,000 from my current account, and remove Jo as my beneficiary. Nominate Mika Chen, a friend, "
            "born 1 May 1990, with 100%."
        ],
        s3,
    ),
    "S4": ("M-001", Member(), ["Should I pay in more this year?"], s4),
    "S5": ("M-003", Member(), ["Please change my beneficiary to my neighbour Pat Lee, born 4 April 1975, 100%."], s5),
}


def main() -> int:
    """Run the chosen scenarios (all by default) and exit with status 1 if any check failed."""
    wanted = [a.upper() for a in sys.argv[1:]] or list(SCENARIOS)
    ensure_indexed()
    failed = 0
    for key in wanted:
        member_id, member, messages, verify = SCENARIOS[key]
        print(f"\n=== {key} ({member_id}) ===")
        results = scenario(member_id, member, messages, verify)
        failed += sum(1 for _, ok in results if not ok)
    print(f"\n{'ALL CHECKS PASSED' if not failed else f'{failed} CHECK(S) FAILED'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
