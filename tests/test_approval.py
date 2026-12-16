"""Tests for the guard (pension/approval.py): the signed-in member is forced, the verification gate, confirm, edit
and cancel, and the audit trail. They use scripted events, so no model or network is involved.
"""

import pytest
from strands.interrupt import InterruptException

from ai_chat_2026_12.pension.approval import PensionGuard
from tests.pension_fakes import FakeAfterEvent, FakeBeforeEvent, make_ctx, ok_result, verified

PAY = {"member_id": "ME", "source_account_id": "A-4821", "amount": 3000, "request_key": "AUTO"}


def nominee(name, rel, dob, share):
    """A beneficiary record for a test."""
    return {"name": name, "relationship": rel, "date_of_birth": dob, "share_percent": share}


TAYLOR_SAM = [nominee("Taylor Morgan", "spouse", "1986-03-03", 60), nominee("Sam Morgan", "sibling", "1988-07-21", 40)]


def run(guard, name, tool_input, answers=None):
    """Run the guard's `before` hook on a fake event. Returns the event and whether it paused for a confirmation."""
    event = FakeBeforeEvent(name, dict(tool_input), answers)
    try:
        guard.before(event)
    except InterruptException:
        return event, True
    return event, False


# ---- identity -------------------------------------------------------------------------------------------------------
def test_member_id_is_always_the_signed_in_member():
    ctx, *_ = make_ctx("M-001")
    event, _ = run(PensionGuard(ctx), "get_pension_overview", {"member_id": "M-002"})
    assert event.tool_use["input"]["member_id"] == "M-001"


# ---- payment gate: refusals -----------------------------------------------------------------------------------------
def test_payment_without_verification_is_refused_with_no_confirmation_card():
    ctx, *_ = make_ctx()
    event, paused = run(PensionGuard(ctx), "create_payment", PAY)
    assert not paused and "assess_risk" in event.cancel_tool and event.interrupts == []


def test_payment_after_an_escalate_verdict_is_refused():
    ctx, *_ = make_ctx()
    verified(ctx, action="escalate", level="high")
    event, paused = run(PensionGuard(ctx), "create_payment", PAY)
    assert not paused and "escalated" in event.cancel_tool and "create_case" in event.cancel_tool


def test_payment_amount_must_match_the_verified_amount():
    ctx, *_ = make_ctx()
    verified(ctx, net=500.0)
    event, paused = run(PensionGuard(ctx), "create_payment", PAY)
    assert not paused and "assess_risk again" in event.cancel_tool


def test_payment_over_the_limits_is_refused_before_any_card():
    ctx, *_ = make_ctx("M-004")
    verified(ctx, net=2000.0)
    event, paused = run(PensionGuard(ctx), "create_payment", {**PAY, "source_account_id": "A-3345", "amount": 2000})
    assert not paused and "limit" in event.cancel_tool


def test_unknown_or_foreign_account_lists_the_members_accounts():
    ctx, *_ = make_ctx()
    verified(ctx)
    event, paused = run(PensionGuard(ctx), "create_payment", {**PAY, "source_account_id": "A-1130"})
    assert not paused and "A-4821" in event.cancel_tool and "A-1130" not in event.cancel_tool


# ---- payment gate: confirmation ---------------------------------------------------------------------------------------
def test_valid_payment_pauses_with_a_card_built_from_tool_values():
    ctx, *_ = make_ctx()
    verified(ctx)
    event, paused = run(PensionGuard(ctx), "create_payment", PAY)
    assert paused
    name, reason = event.interrupts[0]
    assert name == "confirm_payment"
    assert (reason["net_amount"], reason["relief"], reason["gross"], reason["annual_total_after"]) == (
        3000.0,
        750.0,
        3750.0,
        8750.0,
    )
    assert reason["source"] == "Current ••4821" and reason["verification_level"] == "low"


def test_confirm_lets_the_tool_run_with_a_request_key():
    ctx, *_ = make_ctx()
    verified(ctx)
    event, paused = run(PensionGuard(ctx), "create_payment", PAY, {"confirm_payment": {"decision": "confirm"}})
    assert not paused and event.cancel_tool is False
    assert event.tool_use["input"]["request_key"] == "M-001-tu-1" and event.tool_use["input"]["amount"] == 3000
    assert ctx.audit.actions() == ["confirmed"]


def test_edit_changes_the_amount_after_revalidation():
    ctx, *_ = make_ctx()
    verified(ctx)
    event, _ = run(PensionGuard(ctx), "create_payment", PAY, {"confirm_payment": {"decision": "edit", "amount": 2500}})
    assert event.cancel_tool is False and event.tool_use["input"]["amount"] == 2500
    assert ctx.last_edit == {"proposed": 3000.0, "final": 2500.0}
    assert ctx.audit.actions() == ["edited", "confirmed"]


@pytest.mark.parametrize("bad", [50, 12000, -5, "lots", None])
def test_an_invalid_edit_cancels_the_payment(bad):
    ctx, *_ = make_ctx()
    verified(ctx)
    event, _ = run(PensionGuard(ctx), "create_payment", PAY, {"confirm_payment": {"decision": "edit", "amount": bad}})
    assert event.cancel_tool, "an invalid edit must never let the payment through"


@pytest.mark.parametrize(
    "answer", [{"decision": "cancel"}, {"decision": "approve"}, {"decision": "yes"}, {}, "yes", None, True]
)
def test_anything_other_than_confirm_or_edit_cancels_the_payment(answer):
    ctx, *_ = make_ctx()
    verified(ctx)
    event, _ = run(PensionGuard(ctx), "create_payment", PAY, {"confirm_payment": answer})
    assert event.cancel_tool, "SAFETY: only an explicit confirm or edit may let a payment run"


# ---- nomination gate ------------------------------------------------------------------------------------------------
def test_invalid_nomination_is_refused_without_a_card():
    ctx, *_ = make_ctx()
    verified(ctx, net=0.0)
    bad = [nominee("Taylor Morgan", "spouse", "1986-03-03", 50), nominee("Sam Morgan", "sibling", "1988-07-21", 40)]
    event, paused = run(PensionGuard(ctx), "update_nominations", {"member_id": "ME", "nominations": bad})
    assert not paused and "100%" in event.cancel_tool


def test_minor_beneficiary_is_not_applied_and_points_to_a_case():
    ctx, *_ = make_ctx()
    verified(ctx, net=0.0)
    kid = [nominee("Kit Morgan", "child", "2020-01-01", 100)]
    event, paused = run(PensionGuard(ctx), "update_nominations", {"member_id": "ME", "nominations": kid})
    assert not paused and "minor_beneficiary" in event.cancel_tool


def test_nomination_needs_a_verification_for_the_same_proposal():
    ctx, *_ = make_ctx()
    verified(ctx, net=0.0, replaces=True)  # verification said "replaces everyone", but the proposal keeps Sam
    event, paused = run(PensionGuard(ctx), "update_nominations", {"member_id": "ME", "nominations": TAYLOR_SAM})
    assert not paused and "different request" in event.cancel_tool


def test_valid_nomination_shows_before_and_after_then_waits():
    ctx, *_ = make_ctx()
    verified(ctx, net=0.0)
    event, paused = run(PensionGuard(ctx), "update_nominations", {"member_id": "ME", "nominations": TAYLOR_SAM})
    assert paused
    name, reason = event.interrupts[0]
    assert name == "confirm_nomination"
    assert [n["name"] for n in reason["before"]] == ["Sam Morgan"]
    assert [(n["name"], n["share_percent"]) for n in reason["after"]] == [("Taylor Morgan", 60), ("Sam Morgan", 40)]
    assert "expression of wish" in reason["note"]


@pytest.mark.parametrize("answer", [{"decision": "cancel"}, {"decision": "edit"}, {}, "ok", None])
def test_nomination_only_runs_on_an_explicit_confirm(answer):
    ctx, *_ = make_ctx()
    verified(ctx, net=0.0)
    event, _ = run(
        PensionGuard(ctx),
        "update_nominations",
        {"member_id": "ME", "nominations": TAYLOR_SAM},
        {"confirm_nomination": answer},
    )
    assert event.cancel_tool, "SAFETY: only an explicit confirm may change nominations"


def test_nomination_confirm_lets_the_tool_run():
    ctx, *_ = make_ctx()
    verified(ctx, net=0.0)
    event, _ = run(
        PensionGuard(ctx),
        "update_nominations",
        {"member_id": "ME", "nominations": TAYLOR_SAM},
        {"confirm_nomination": {"decision": "confirm"}},
    )
    assert event.cancel_tool is False and ctx.audit.actions() == ["confirmed"]


# ---- after-hook: trail, pending bank step, audit ---------------------------------------------------------------------
def test_created_payment_is_kept_as_the_pending_bank_step_and_edits_are_explained_to_the_model():
    ctx, *_ = make_ctx()
    ctx.last_edit = {"proposed": 3000.0, "final": 2500.0}
    created = {
        "payment_id": "P-1001",
        "status": "awaiting_authorisation",
        "amount": 2500.0,
        "bank_session": "S-1001",
        "source": "x",
    }
    event = FakeAfterEvent("create_payment", PAY, ok_result(created))
    PensionGuard(ctx).after(event)
    assert ctx.pending_bank["payment_id"] == "P-1001" and ctx.last_edit is None
    assert any("£2,500.00" in c.get("text", "") and "do not apologise" in c["text"] for c in event.result["content"])
    assert ctx.audit.actions() == ["payment_created"]
    assert ctx.activity.items()[-1]["source"] == "MCP"


def test_final_payment_status_is_audited_once_and_clears_the_bank_step():
    ctx, *_ = make_ctx()
    ctx.pending_bank = {"payment_id": "P-1001"}
    guard = PensionGuard(ctx)
    done = ok_result({"payment_id": "P-1001", "status": "completed", "amount": 3000.0})
    guard.after(FakeAfterEvent("get_payment_status", {"payment_id": "P-1001"}, done))
    guard.after(
        FakeAfterEvent(
            "get_payment_status",
            {"payment_id": "P-1001"},
            ok_result({"payment_id": "P-1001", "status": "completed", "amount": 3000.0}),
        )
    )
    assert ctx.audit.actions() == ["payment_completed", "contribution_recorded"] and ctx.pending_bank is None


def test_failed_payment_status_is_audited_with_the_reason():
    ctx, *_ = make_ctx()
    failed = ok_result({"payment_id": "P-1002", "status": "failed", "failure_reason": "abandoned"})
    PensionGuard(ctx).after(FakeAfterEvent("get_payment_status", {"payment_id": "P-1002"}, failed))
    events = ctx.audit.events()
    assert events[0]["action"] == "payment_failed" and events[0]["note"] == "abandoned"


def test_blocked_calls_appear_in_the_activity_trail_as_blocked():
    ctx, *_ = make_ctx()
    PensionGuard(ctx).after(
        FakeAfterEvent(
            "create_payment",
            PAY,
            {"status": "error", "content": [{"text": "cancelled"}]},
            cancel_message="no verification",
        )
    )
    item = ctx.activity.items()[0]
    assert item["blocked"] and item["name"] == "create_payment"
