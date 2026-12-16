"""Change Verification Agent, served over A2A.

The language model only wraps the result: the score comes from a deterministic tool (rules.score_change_risk).

Run:  python -m ai_chat_2026_12.services.verification_a2a.server
"""

from __future__ import annotations

import json
import os

from strands import Agent, tool
from strands.multiagent.a2a import A2AServer

from ai_chat_2026_12.pension import rules
from ai_chat_2026_12.pension.models import build_model

HOST = "127.0.0.1"
PORT = int(os.environ.get("VERIFICATION_A2A_PORT", "8003"))

SYSTEM_PROMPT = (
    "You are a change verification agent for a pension provider. When given facts about a requested change, call "
    "score_change_risk exactly once with those facts, then reply with ONLY the JSON text the tool returned, unchanged. "
    "Do not add words, explanations or formatting."
)


def assess_change_risk(
    details_changed_days_ago: int | None,
    newest_account_linked_days_ago: int | None,
    net_amount: float,
    replaces_all_beneficiaries: bool,
    vulnerability_flag: bool,
) -> str:
    """Plain function behind the tool, so it can be tested without a model."""
    return json.dumps(
        rules.score_change_risk(
            details_changed_days_ago,
            newest_account_linked_days_ago,
            net_amount,
            replaces_all_beneficiaries,
            vulnerability_flag,
        )
    )


@tool
def score_change_risk(
    details_changed_days_ago: int | None,
    newest_account_linked_days_ago: int | None,
    net_amount: float,
    replaces_all_beneficiaries: bool,
    vulnerability_flag: bool,
) -> str:
    """Score the risk of a requested pension payment and/or beneficiary change. Returns JSON with score, level, factors, vulnerability and action.

    Args:
        details_changed_days_ago: Days since the member's contact details changed, or null if not recently.
        newest_account_linked_days_ago: Days since the payment account was linked, or null if no payment is requested.
        net_amount: Net payment amount in GBP (0 if no payment is requested).
        replaces_all_beneficiaries: True if the change removes every existing beneficiary.
        vulnerability_flag: True if the member's account carries a vulnerability flag.
    """
    return assess_change_risk(
        details_changed_days_ago,
        newest_account_linked_days_ago,
        net_amount,
        replaces_all_beneficiaries,
        vulnerability_flag,
    )


def build_agent() -> Agent:
    return Agent(
        name="Change Verification Agent",
        description=(
            "Assesses fraud and vulnerability risk for a requested pension payment or beneficiary change and "
            "recommends proceed, flag or escalate."
        ),
        model=build_model(),
        tools=[score_change_risk],
        system_prompt=SYSTEM_PROMPT,
        callback_handler=None,
    )


if __name__ == "__main__":
    A2AServer(agent=build_agent(), host=HOST, port=PORT).serve()
