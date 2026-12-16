"""The assistant's local tools. Every number and decision comes from deterministic code (rules.py)."""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any

from strands import tool

from ai_chat_2026_12.pension import rules
from ai_chat_2026_12.pension.audit import CASE_TYPES
from ai_chat_2026_12.pension.context import AssistantContext

VERIFICATION_KEYS = {"score", "level", "factors", "vulnerability", "action"}


def parse_verification(text: str) -> dict[str, Any]:
    """Extract and check the verification agent's JSON reply. Raises ValueError if it is not usable."""
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError("no JSON in the verification reply")
    data = json.loads(match.group(0))
    if not VERIFICATION_KEYS <= set(data) or data["action"] not in {"proceed", "flag", "escalate"}:
        raise ValueError("verification reply is missing required fields")
    return data


def make_local_tools(ctx: AssistantContext) -> list:
    """Build the assistant's six local tools.

    They close over `ctx` (the signed-in member's session) so no globals are needed. The docstring of each tool is what
    the model reads when deciding whether and how to call it, so they are written as instructions.
    """

    @tool
    def search_rules(query: str) -> str:
        """Search the scheme rules document and return the most relevant passages with page numbers.

        Use this for any question about contribution limits, tax relief, nominations, security checks or what the
        assistant can do. Answer only from what it returns, and cite the page like (p. 2).

        Args:
            query: A natural-language search query.
        """
        return ctx.rag.search_text(query)

    @tool
    def calculate_contribution(net_amount: float) -> str:
        """Check a one-off payment against the scheme limits and work out the amount added and the total.

        Always call this before create_payment. Returns JSON: valid, net, relief, gross, annual_total_after,
        max_payable_net and a message. If valid is false, explain the message and offer max_payable_net.

        Args:
            net_amount: The amount the member would pay, in GBP.
        """
        ov = ctx.overview()
        if "error" in ov:
            return json.dumps(ov)
        return json.dumps(rules.calculate_contribution(net_amount, ov["gross_contributions_this_tax_year"]))

    @tool
    def validate_nomination(nominations: list[dict[str, Any]]) -> str:
        """Check a complete proposed list of beneficiaries against the scheme rules before changing anything.

        Returns JSON: valid, errors, needs_review. If needs_review is true a beneficiary is under 18 and a colleague
        must review (use create_case with case_type 'minor_beneficiary').

        Args:
            nominations: The FULL proposed list. Each item: name, relationship, date_of_birth (YYYY-MM-DD), share_percent.
        """
        return json.dumps(rules.validate_nomination(nominations))

    @tool
    async def assess_risk(net_amount: float = 0.0, proposed_nominations: list[dict[str, Any]] | None = None) -> str:
        """Ask the independent verification agent to assess fraud and vulnerability risk. REQUIRED before create_payment or update_nominations.

        Returns JSON: score, level, factors, vulnerability and action ('proceed', 'flag' or 'escalate'). If the action
        is 'escalate', do not make the change: create a case for a colleague instead.

        Args:
            net_amount: The net payment amount in GBP, or 0 if no payment is requested.
            proposed_nominations: The FULL proposed beneficiary list if a nomination change is requested, otherwise omit.
        """
        overview, current = await asyncio.gather(
            asyncio.to_thread(ctx.overview), asyncio.to_thread(ctx.current_nominations)
        )
        if "error" in overview:
            ctx.verification = None
            return json.dumps(overview)
        replaces_all = bool(proposed_nominations) and rules.replaces_all_beneficiaries(current, proposed_nominations)
        facts = {
            "details_changed_days_ago": overview["details_changed_days_ago"],
            "newest_account_linked_days_ago": overview["newest_account_linked_days_ago"] if net_amount > 0 else None,
            "net_amount": net_amount,
            "replaces_all_beneficiaries": replaces_all,
            "vulnerability_flag": overview["vulnerability_flag"],
        }
        try:
            reply = await ctx.verifier(f"Assess this change. Facts: {json.dumps(facts)}")
            result = parse_verification(str(reply))
        except Exception as exc:  # unreachable service or unusable reply: never proceed on a guess
            ctx.verification = None
            return json.dumps(
                {
                    "error": "VERIFICATION_UNAVAILABLE",
                    "message": f"Verification could not be completed ({exc}). Do not proceed.",
                }
            )
        ctx.verification = {
            **result,
            "member_id": ctx.member_id,
            "net_amount": float(net_amount),
            "replaces_all": replaces_all,
        }
        return json.dumps(result)

    @tool
    def create_case(
        case_type: str, reason: str, summary: str, proposed_nominations: list[dict[str, Any]] | None = None
    ) -> str:
        """Hand the request to a human colleague. Use for 'escalation' (high risk), 'vulnerability', 'minor_beneficiary' or 'adviser_request'.

        For 'minor_beneficiary' you MUST first have the COMPLETE proposed beneficiary list (every person's full name,
        relationship, date of birth and share, totalling 100%) and pass it as proposed_nominations. If anything is
        missing, ask the member for it instead of creating a case. Create the case only once.

        Args:
            case_type: One of escalation, vulnerability, minor_beneficiary, adviser_request.
            reason: A short, neutral reason.
            summary: What the member asked for, in one or two sentences.
            proposed_nominations: The FULL proposed beneficiary list (required for minor_beneficiary).
        """
        if case_type not in CASE_TYPES:
            return json.dumps({"error": "INVALID_CASE_TYPE", "allowed": list(CASE_TYPES)})
        payload = None
        if case_type == "minor_beneficiary":
            check = rules.validate_nomination(proposed_nominations or [])
            if not check["valid"]:
                return json.dumps(
                    {
                        "error": "INCOMPLETE_PROPOSAL",
                        "message": "No case was created. Ask the member for the missing details: "
                        + " ".join(check["errors"]),
                    }
                )
            if not check["needs_review"]:
                return json.dumps(
                    {"error": "NOT_NEEDED", "message": "No beneficiary is under 18, so no case is needed."}
                )
            payload = {"proposed": proposed_nominations, "before": ctx.current_nominations()}
        v = ctx.verification or {}
        name = ctx.member_name()
        case = ctx.cases.add(
            case_type,
            ctx.member_id,
            name,
            reason,
            summary,
            factors=v.get("factors", []),
            vulnerability=bool(v.get("vulnerability")) or case_type == "vulnerability",
            payload=payload,
        )
        action = "handoff" if case_type == "adviser_request" else "escalated"
        ctx.audit.add(
            ctx.member_id,
            action,
            note=reason,
            case_id=case["case_id"],
            case_type=case_type,
            verification_level=v.get("level"),
        )
        return json.dumps({"case_id": case["case_id"], "status": "open"})

    @tool
    def list_my_requests() -> str:
        """List this member's requests that were handed to a colleague, with their current status and any decision note.

        Use when the member asks what happened to a request. Statuses: open (received), acknowledged (a colleague is
        looking at it), approved (the change has been made), rejected, resolved.
        """
        rows = [
            {
                "case_id": c["case_id"],
                "type": c["type"],
                "status": c["status"],
                "reason": c["reason"],
                "decided_by": c["decided_by"],
                "decision_note": c["decision_note"],
            }
            for c in ctx.cases.for_member(ctx.member_id)
        ]
        return json.dumps({"requests": rows})

    return [search_rules, calculate_contribution, validate_nomination, assess_risk, create_case, list_my_requests]
