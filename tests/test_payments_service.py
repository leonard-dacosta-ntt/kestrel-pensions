"""Tests for the payments service logic: amount and account checks, the yearly limit, one payment per request, only
the bank can finish a payment, a failed payment credits nothing, and expiry.
"""

import pytest

from ai_chat_2026_12.pension.mock_data import fresh_members
from ai_chat_2026_12.services.payments_mcp.service import PaymentService


class Clock:
    """A fake clock, so expiry can be tested without waiting."""

    def __init__(self):
        self.now = 0.0

    def __call__(self):
        """The fake current time."""
        return self.now


@pytest.fixture
def notified():
    """A list that collects the 'payment completed' notifications."""
    return []


@pytest.fixture
def svc(notified):
    """A payments service wired to the demo members and a fake pension service."""
    members = fresh_members()
    return PaymentService(
        members=members,
        allowance_lookup=lambda mid: members[mid]["gross_contributions_this_tax_year"],
        notify=notified.append,
    )


def make(svc, amount=3000, member="M-001", acct="A-4821", key="k1"):
    """Create a payment with sensible defaults (override only what a test cares about)."""
    return svc.create_payment(member, acct, amount, key)


def test_valid_create_awaits_authorisation(svc):
    p = make(svc)
    assert p["status"] == "awaiting_authorisation" and p["amount"] == 3000.00
    assert p["source"] == "Current ••4821" and p["payment_id"].startswith("P-") and p["bank_session"].startswith("S-")


@pytest.mark.parametrize("amount", [99.99, 10000.01, 0, -5])
def test_amount_out_of_range(svc, amount):
    assert make(svc, amount)["error"] == "AMOUNT_OUT_OF_RANGE"


def test_account_must_be_linked_to_the_member(svc):
    assert make(svc, acct="A-1130")["error"] == "ACCOUNT_NOT_LINKED"  # Riley's account, Alex's request
    assert make(svc, acct="A-0000")["error"] == "ACCOUNT_NOT_LINKED"


def test_holder_name_must_match():
    members = fresh_members()
    members["M-001"]["linked_accounts"][0]["holder"] = "Someone Else"
    svc = PaymentService(members=members)
    assert svc.create_payment("M-001", "A-4821", 500, "k")["error"] == "ACCOUNT_NAME_MISMATCH"


def test_annual_limit_is_enforced_with_the_maximum(svc):
    r = make(svc, 2000, member="M-004", acct="A-3345")
    assert r["error"] == "ANNUAL_LIMIT_EXCEEDED" and r["max_payable_net"] == 1600.00
    assert make(svc, 1600, member="M-004", acct="A-3345", key="k2")["status"] == "awaiting_authorisation"


def test_allowance_lookup_failure_creates_no_payment():
    def boom(_):
        """An allowance lookup that always fails."""
        raise RuntimeError("down")

    svc = PaymentService(allowance_lookup=boom)
    assert svc.create_payment("M-001", "A-4821", 500, "k")["error"] == "ALLOWANCE_UNAVAILABLE"


def test_same_request_key_never_pays_twice(svc):
    a, b = make(svc, key="same"), make(svc, key="same")
    assert a["payment_id"] == b["payment_id"]
    assert make(svc, key="other")["payment_id"] != a["payment_id"]


def test_only_the_bank_can_complete_and_it_notifies_once(svc, notified):
    p = make(svc)
    assert svc.get_payment_status(p["payment_id"])["status"] == "awaiting_authorisation"
    done = svc.bank_decision(p["bank_session"], "authorise")
    assert done["status"] == "completed"
    svc.get_payment_status(p["payment_id"])
    svc.get_payment_status(p["payment_id"])
    assert len(notified) == 1
    assert notified[0] == {
        "payment_id": p["payment_id"],
        "member_id": "M-001",
        "net": 3000.0,
        "relief": 750.0,
        "gross": 3750.0,
    }


@pytest.mark.parametrize(("decision", "reason"), [("decline", "declined"), ("abandon", "abandoned")])
def test_failed_payments_record_nothing(svc, notified, decision, reason):
    p = make(svc)
    r = svc.bank_decision(p["bank_session"], decision)
    assert r["status"] == "failed" and r["failure_reason"] == reason
    assert notified == []


def test_an_abandoned_payment_cannot_be_authorised_later(svc, notified):
    p = make(svc)
    svc.bank_decision(p["bank_session"], "abandon")
    r = svc.bank_decision(p["bank_session"], "authorise")
    assert r["error"] == "ALREADY_FINAL" and r["status"] == "failed"
    assert notified == []


def test_failed_notification_is_retried_on_status_read(notified):
    calls = {"n": 0}

    def flaky(payload):
        """A notification that fails the first time and works after."""
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("pension service down")
        notified.append(payload)

    svc = PaymentService(notify=flaky)
    p = svc.create_payment("M-001", "A-4821", 500, "k")
    svc.bank_decision(p["bank_session"], "authorise")
    assert notified == []
    svc.get_payment_status(p["payment_id"])
    assert len(notified) == 1


def test_payment_expires_if_never_authorised(notified):
    clock = Clock()
    svc = PaymentService(notify=notified.append, ttl_seconds=60, clock=clock)
    p = svc.create_payment("M-001", "A-4821", 500, "k")
    clock.now = 61
    s = svc.get_payment_status(p["payment_id"])
    assert s["status"] == "failed" and s["failure_reason"] == "expired"
    assert svc.bank_decision(p["bank_session"], "authorise")["error"] == "ALREADY_FINAL"
    assert notified == []


def test_invalid_decision_and_unknown_session(svc):
    p = make(svc)
    assert svc.bank_decision(p["bank_session"], "maybe")["error"] == "INVALID_DECISION"
    assert svc.bank_decision("S-0", "authorise")["error"] == "SESSION_NOT_FOUND"
