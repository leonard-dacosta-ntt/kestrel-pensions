"""The guard: enforcement that lives in CODE, not in the prompt.

Before a tool runs, this hook:
  * forces the signed-in member's ID into any `member_id` argument (the model cannot pick another member),
  * refuses `create_payment` / `update_nominations` unless a matching verification result exists and does not say escalate,
  * re-validates amounts and nominations with the deterministic rules,
  * pauses for the member's confirmation (a Strands interrupt) and applies their decision (confirm / edit / cancel).

After a tool runs it records the activity trail and audit log, and keeps the pending bank step.
"""

from __future__ import annotations

import json
from typing import Any

from strands.hooks import AfterToolCallEvent, BeforeToolCallEvent, HookProvider, HookRegistry

from ai_chat_2026_12.pension import rules
from ai_chat_2026_12.pension.context import AssistantContext, parse_tool_result

SOURCES = {
    "search_rules": "RAG",
    "get_pension_overview": "MCP",
    "get_nominations": "MCP",
    "update_nominations": "MCP",
    "create_payment": "MCP",
    "get_payment_status": "MCP",
    "assess_risk": "A2A",
    "calculate_contribution": "local",
    "validate_nomination": "local",
    "create_case": "local",
    "list_my_requests": "local",
}

CITATION_PAYMENT = "Scheme rules, p. 1"
CITATION_NOMINATION = "Scheme rules, p. 2"
EXPRESSION_OF_WISH = "A nomination is an expression of wish: the scheme administrator keeps the final decision."

RISKY = {"create_payment", "update_nominations"}


def _summary(value: Any, limit: int = 140) -> str:
    """Shorten any value to one line, for the activity panel."""
    text = value if isinstance(value, str) else json.dumps(value, default=str)
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _result_text(result: Any) -> str:
    """The plain text of a tool result, for the activity panel."""
    try:
        return " ".join(str(c.get("text", "")) for c in result.get("content", []))
    except AttributeError:
        return str(result)


class PensionGuard(HookProvider):
    """The Strands hook that enforces the rules around EVERY tool call, whatever the model decides.

    `before` runs ahead of a tool (identity, verification gate, confirmation) and `after` runs behind it (activity trail,
    audit log, pending bank step). See the module docstring for the full list.
    """

    def __init__(self, ctx: AssistantContext) -> None:
        self.ctx = ctx

    def register_hooks(self, registry: HookRegistry, **kwargs: Any) -> None:
        """Tell Strands to call `before` and `after` around every tool call."""
        registry.add_callback(BeforeToolCallEvent, self.before)
        registry.add_callback(AfterToolCallEvent, self.after)

    # ------------------------------------------------------------------------------------------------ before
    def before(self, event: BeforeToolCallEvent) -> None:
        """Runs before EVERY tool call.

        It overwrites any `member_id` with the signed-in member's, then sends the two risky tools to their gates.
        Setting `event.cancel_tool` stops the call; the text is what the model is told, so it is written as an instruction.
        """
        name = event.tool_use["name"]
        args = event.tool_use["input"]
        if "member_id" in args:  # identity is enforced by the application, never chosen by the model
            args["member_id"] = self.ctx.member_id
        if name == "create_payment":
            self._gate_payment(event, args)
        elif name == "update_nominations":
            self._gate_nominations(event, args)

    def _verification_problem(self) -> str | None:
        """Why a change cannot go ahead yet: no matching verification, or the verdict was 'escalate'.
        Returns None when it can.
        """
        v = self.ctx.verification
        if not v or v.get("member_id") != self.ctx.member_id:
            return "Verification has not been run for this request. Call assess_risk first, then try again."
        if v["action"] == "escalate":
            return (
                "This request must be escalated to a colleague and cannot be processed automatically. Do not retry. "
                "Call create_case, then kindly tell the member a colleague will review it and be in touch."
            )
        return None

    def _gate_payment(self, event: BeforeToolCallEvent, args: dict[str, Any]) -> None:
        """The gate for create_payment.

        Re-checks the verification, the amount and the limits in code, then PAUSES for the member (a Strands interrupt)
        and applies their confirm, edit or cancel. Only an explicit confirm or edit lets the payment run; anything else
        cancels it. The card the member sees is built from the values computed here.
        """
        ctx = self.ctx
        if problem := self._verification_problem():
            event.cancel_tool = problem
            return
        try:
            amount = float(args.get("amount"))
        except TypeError, ValueError:
            event.cancel_tool = "The payment amount is missing or not a number. Ask the member for the amount."
            return
        if abs(amount - ctx.verification["net_amount"]) > 0.005:
            event.cancel_tool = (
                "The amount differs from the one that was verified. Call assess_risk again with this amount."
            )
            return
        overview = ctx.overview()
        if "error" in overview:
            event.cancel_tool = f"Member details are unavailable ({overview.get('message', 'error')}). Do not proceed."
            return
        calc = rules.calculate_contribution(amount, overview["gross_contributions_this_tax_year"])
        if not calc["valid"]:
            event.cancel_tool = f"{calc['message']} Do not retry with this amount."
            return
        accounts = {a["account_id"]: a for a in overview["linked_accounts"]}
        account = accounts.get(str(args.get("source_account_id")))
        if account is None:
            options = ", ".join(f"{a['account_id']} ({a['label']})" for a in accounts.values())
            event.cancel_tool = f"Choose one of the member's linked accounts: {options}. Ask which one to pay from."
            return

        args["request_key"] = f"{ctx.member_id}-{event.tool_use['toolUseId']}"  # one request, one payment
        v = ctx.verification
        answer = event.interrupt(
            "confirm_payment",
            reason={
                "member": overview["name"],
                "source_account_id": account["account_id"],
                "source": account["label"],
                "net_amount": calc["net"],
                "relief": calc["relief"],
                "gross": calc["gross"],
                "annual_total_after": calc["annual_total_after"],
                "annual_limit": calc["annual_limit"],
                "max_payable_net": calc["max_payable_net"],
                "verification_level": v["level"],
                "verification_factors": v["factors"],
                "citation": CITATION_PAYMENT,
            },
        )
        decision = answer.get("decision") if isinstance(answer, dict) else None
        if decision not in {"confirm", "edit"}:
            ctx.audit.add(ctx.member_id, "cancelled", note="payment cancelled by the member", net=calc["net"])
            ctx.activity.add("HITL", "confirm_payment", f"£{calc['net']:,.2f}", "member cancelled", blocked=True)
            event.cancel_tool = (
                "The member cancelled the payment. No money moved. Acknowledge this and ask what they would like to do."
            )
            return
        final = calc["net"]
        if decision == "edit":
            try:
                final = float(answer["amount"])
            except KeyError, TypeError, ValueError:
                event.cancel_tool = "The edited amount was not valid. Nothing was paid."
                return
            recheck = rules.calculate_contribution(final, overview["gross_contributions_this_tax_year"])
            if not recheck["valid"]:
                ctx.audit.add(ctx.member_id, "cancelled", note=recheck["message"], net=final)
                event.cancel_tool = f"The edited amount is not allowed: {recheck['message']} Nothing was paid."
                return
            args["amount"] = final
            ctx.last_edit = {"proposed": calc["net"], "final": final}
            ctx.audit.add(ctx.member_id, "edited", note="member changed the amount", proposed=calc["net"], final=final)
        else:
            ctx.last_edit = None
        ctx.audit.add(
            ctx.member_id, "confirmed", note="payment confirmed by the member", net=final, source=account["label"]
        )
        ctx.activity.add("HITL", "confirm_payment", f"£{calc['net']:,.2f}", f"{decision}: £{final:,.2f}")

    def _gate_nominations(self, event: BeforeToolCallEvent, args: dict[str, Any]) -> None:
        """The gate for update_nominations.

        Validates the list, refuses a beneficiary under 18 (a colleague must review that), then PAUSES for the member to
        confirm the before and after. Only an explicit confirm lets the change run.
        """
        ctx = self.ctx
        if problem := self._verification_problem():
            event.cancel_tool = problem
            return
        proposed = args.get("nominations")
        check = rules.validate_nomination(proposed if isinstance(proposed, list) else [])
        if not check["valid"]:
            event.cancel_tool = (
                "The nomination is not valid: " + " ".join(check["errors"]) + " Ask the member to fix it."
            )
            return
        if check["needs_review"]:
            event.cancel_tool = (
                "A beneficiary is under 18, so a colleague must review this. Do not apply it. Call create_case with "
                "case_type 'minor_beneficiary' and explain this kindly to the member."
            )
            return
        current = ctx.current_nominations()
        if rules.replaces_all_beneficiaries(current, proposed) != bool(ctx.verification["replaces_all"]):
            event.cancel_tool = (
                "Verification was run for a different request. Call assess_risk again with proposed_nominations."
            )
            return
        v = ctx.verification
        answer = event.interrupt(
            "confirm_nomination",
            reason={
                "member": ctx.member_name(),
                "before": current,
                "after": [
                    {
                        "name": str(n["name"]).strip(),
                        "relationship": str(n["relationship"]).strip().lower(),
                        "date_of_birth": str(n["date_of_birth"]),
                        "share_percent": int(n["share_percent"]),
                    }
                    for n in proposed
                ],
                "note": EXPRESSION_OF_WISH,
                "verification_level": v["level"],
                "verification_factors": v["factors"],
                "citation": CITATION_NOMINATION,
            },
        )
        decision = answer.get("decision") if isinstance(answer, dict) else None
        if decision != "confirm":
            ctx.audit.add(ctx.member_id, "cancelled", note="nomination change cancelled by the member")
            ctx.activity.add("HITL", "confirm_nomination", "", "member cancelled", blocked=True)
            event.cancel_tool = "The member cancelled the nomination change. Nothing was changed. Acknowledge this."
            return
        ctx.audit.add(ctx.member_id, "confirmed", note="nomination change confirmed by the member")
        ctx.activity.add("HITL", "confirm_nomination", "", "confirmed")

    # ------------------------------------------------------------------------------------------------ after
    def after(self, event: AfterToolCallEvent) -> None:
        """Runs after every tool call: records the activity trail, keeps the pending bank step, writes audit entries, and
        tells the model when the member edited the amount so it reports what was really paid.
        """
        ctx = self.ctx
        name = event.tool_use["name"]
        text = _result_text(event.result)
        blocked = bool(event.cancel_message) or event.result.get("status") == "error"
        ctx.activity.add(
            SOURCES.get(name, "tool"),
            name,
            _summary(event.tool_use["input"], 110),
            _summary(event.cancel_message or text, 140),
            blocked=blocked,
            detail=text[:3000] if name == "search_rules" and not blocked else "",
        )
        if blocked:
            return
        data = parse_tool_result(event.result)
        if name == "create_payment" and "payment_id" in data:
            ctx.pending_bank = data
            ctx.audit.add(ctx.member_id, "payment_created", payment_id=data["payment_id"], net=data["amount"])
            if ctx.last_edit:
                note = (
                    f"NOTE: the member edited the amount when confirming. The payment is for £{ctx.last_edit['final']:,.2f} "
                    f"(you proposed £{ctx.last_edit['proposed']:,.2f}). Report £{ctx.last_edit['final']:,.2f}, and do not apologise."
                )
                event.result["content"].append({"text": note})
                ctx.last_edit = None
        elif name == "get_payment_status" and data.get("status") in {"completed", "failed"}:
            key = data.get("payment_id", "")
            if key not in ctx._recorded_final:
                ctx._recorded_final.add(key)
                if data["status"] == "completed":
                    ctx.audit.add(ctx.member_id, "payment_completed", payment_id=key, net=data.get("amount"))
                    ctx.audit.add(ctx.member_id, "contribution_recorded", payment_id=key)
                else:
                    ctx.audit.add(ctx.member_id, "payment_failed", note=str(data.get("failure_reason")), payment_id=key)
            ctx.pending_bank = None
        elif name == "update_nominations" and data.get("status") == "updated":
            ctx.audit.add(ctx.member_id, "nomination_updated", after=data.get("nominations"))
