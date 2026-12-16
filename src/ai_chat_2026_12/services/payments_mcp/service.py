"""Payments service core: an open-banking-style payment lifecycle, simulated.

A payment is created as ``awaiting_authorisation``. ONLY ``bank_decision`` (called by the bank simulation route, never
by the agent) can move it to ``completed`` or ``failed``. On completion the pension service is notified (a stand-in for a
payment-provider webhook); on failure nothing is recorded. All data is fictional.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from typing import Any

from ai_chat_2026_12.pension import rules
from ai_chat_2026_12.pension.mock_data import fresh_members

log = logging.getLogger("payments")

AWAITING = "awaiting_authorisation"
COMPLETED = "completed"
FAILED = "failed"
DECISIONS = {"authorise": COMPLETED, "decline": "declined", "abandon": "abandoned"}


class PaymentService:
    """The payment provider's logic: create payments, report their status, and (in this demo) also host the bank's
    decision step. All state is in memory. See the module docstring for the payment lifecycle.
    """

    def __init__(
        self,
        members: dict[str, dict[str, Any]] | None = None,
        allowance_lookup: Callable[[str], float] | None = None,
        notify: Callable[[dict[str, Any]], None] | None = None,
        ttl_seconds: float = 900.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._lock = threading.RLock()
        self._members = members if members is not None else fresh_members()
        self._allowance_lookup = allowance_lookup
        self._notify = notify
        self._ttl = ttl_seconds
        self._clock = clock
        self._payments: dict[str, dict[str, Any]] = {}
        self._by_key: dict[str, str] = {}
        self._by_session: dict[str, str] = {}
        self._counter = 1000

    def reset(self) -> None:
        """Forget every payment and start numbering again (demo reset)."""
        with self._lock:
            self._payments, self._by_key, self._by_session, self._counter = {}, {}, {}, 1000

    # --- creating a payment (BR-1, BR-3, BR-4, BR-6) -------------------------------------------------------------
    def create_payment(self, member_id: str, source_account_id: str, amount: float, request_key: str) -> dict[str, Any]:
        """Validate and create a payment that waits for the member's authorisation at the bank.

        Checks the amount range, that the account belongs to the member and the holder name matches, and the yearly limit.
        The same `request_key` always returns the same payment, so a retry can never pay twice.
        """
        with self._lock:
            existing = self._by_key.get(request_key)
            if existing:  # BR-6: the same request never pays twice
                return self._public(self._payments[existing])

            member = self._members.get(member_id)
            if member is None:
                return {"error": "MEMBER_NOT_FOUND", "message": f"No member with ID {member_id}"}

            net = rules.money(amount)
            if net < rules.MIN_PAYMENT or net > rules.MAX_PAYMENT:
                return {
                    "error": "AMOUNT_OUT_OF_RANGE",
                    "message": f"Payments must be between £{rules.MIN_PAYMENT:,.2f} and £{rules.MAX_PAYMENT:,.2f}.",
                }

            account = next((a for a in member["linked_accounts"] if a["account_id"] == source_account_id), None)
            if account is None:
                return {"error": "ACCOUNT_NOT_LINKED", "message": "That account is not linked to this member."}
            if account["holder"].strip().lower() != member["name"].strip().lower():
                return {
                    "error": "ACCOUNT_NAME_MISMATCH",
                    "message": "The account holder name does not match the member.",
                }

            if self._allowance_lookup is not None:
                try:
                    gross_ytd = self._allowance_lookup(member_id)
                except Exception:
                    log.warning(
                        "Could not read the annual allowance for %s; no payment created", member_id, exc_info=True
                    )
                    return {
                        "error": "ALLOWANCE_UNAVAILABLE",
                        "message": "Could not check the annual allowance; no payment was created.",
                    }
                check = rules.calculate_contribution(float(net), gross_ytd)
                if check["rule_failed"] == "BR-3":
                    return {
                        "error": "ANNUAL_LIMIT_EXCEEDED",
                        "message": check["message"],
                        "max_payable_net": check["max_payable_net"],
                    }

            self._counter += 1
            payment_id = f"P-{self._counter}"
            bank_session = f"S-{self._counter}"
            relief = rules.money(net * rules.RELIEF_RATE)
            payment = {
                "payment_id": payment_id,
                "member_id": member_id,
                "source_account_id": source_account_id,
                "source": account["label"],
                "amount": float(net),
                "relief": float(relief),
                "gross": float(net + relief),
                "status": AWAITING,
                "failure_reason": None,
                "bank_session": bank_session,
                "created_at": self._clock(),
                "notified": False,
            }
            self._payments[payment_id] = payment
            self._by_key[request_key] = payment_id
            self._by_session[bank_session] = payment_id
            return self._public(payment)

    # --- reading status -------------------------------------------------------------------------------------------
    def get_payment_status(self, payment_id: str) -> dict[str, Any]:
        """Current status of a payment. Also expires a payment left waiting, and retries a failed 'completed'
        notification to the pension service.
        """
        with self._lock:
            payment = self._payments.get(payment_id)
            if payment is None:
                return {"error": "PAYMENT_NOT_FOUND", "message": f"No payment with ID {payment_id}"}
            self._expire_if_needed(payment)
            if payment["status"] == COMPLETED and not payment["notified"]:
                self._try_notify(payment)  # retry if the first notification failed
            return self._public(payment)

    def bank_info(self, bank_session: str) -> dict[str, Any]:
        """What the mock bank page displays for a bank session."""
        with self._lock:
            payment = self._payment_for_session(bank_session)
            if payment is None:
                return {"error": "SESSION_NOT_FOUND"}
            self._expire_if_needed(payment)
            return {
                "bank_session": bank_session,
                "payee": "Kestrel Pensions (personal pension)",
                "amount": payment["amount"],
                "source": payment["source"],
                "status": payment["status"],
                "failure_reason": payment["failure_reason"],
            }

    # --- the bank's decision: the only way a payment finishes (BR-5, BR-7) ---------------------------------------
    def bank_decision(self, bank_session: str, decision: str) -> dict[str, Any]:
        """The member's decision at the mock bank. The ONLY way a payment moves to completed or failed.

        Once a payment has ended it can never change again: an abandoned payment cannot be authorised later.
        """
        with self._lock:
            payment = self._payment_for_session(bank_session)
            if payment is None:
                return {"error": "SESSION_NOT_FOUND"}
            if decision not in DECISIONS:
                return {"error": "INVALID_DECISION", "message": "Use authorise, decline or abandon."}
            self._expire_if_needed(payment)
            if payment["status"] != AWAITING:  # an abandoned or finished payment can never change later
                return {"error": "ALREADY_FINAL", **self._public(payment)}
            if decision == "authorise":
                payment["status"] = COMPLETED
                self._try_notify(payment)
            else:
                payment["status"] = FAILED
                payment["failure_reason"] = DECISIONS[decision]
            return self._public(payment)

    # --- internals -------------------------------------------------------------------------------------------------
    def _payment_for_session(self, bank_session: str) -> dict[str, Any] | None:
        """Find the payment that belongs to a bank session id."""
        payment_id = self._by_session.get(bank_session)
        return self._payments.get(payment_id) if payment_id else None

    def _expire_if_needed(self, payment: dict[str, Any]) -> None:
        """Mark a payment that was never authorised as failed (expired) once the time limit has passed."""
        if payment["status"] == AWAITING and self._clock() - payment["created_at"] > self._ttl:
            payment["status"] = FAILED
            payment["failure_reason"] = "expired"

    def _try_notify(self, payment: dict[str, Any]) -> None:
        """Tell the pension service about a completed payment. If that fails the payment stays unnotified and the
        attempt is repeated the next time the status is read, so a credit is never lost.
        """
        if self._notify is None:
            payment["notified"] = True
            return
        try:
            self._notify(
                {
                    "payment_id": payment["payment_id"],
                    "member_id": payment["member_id"],
                    "net": payment["amount"],
                    "relief": payment["relief"],
                    "gross": payment["gross"],
                }
            )
            payment["notified"] = True
        except Exception:
            log.warning(
                "Could not tell the pension service that %s completed; will retry on the next status read",
                payment["payment_id"],
                exc_info=True,
            )
            payment["notified"] = False  # retried on the next status read

    @staticmethod
    def _public(payment: dict[str, Any]) -> dict[str, Any]:
        """What a caller may see of a payment (hides internal fields)."""
        keys = ("payment_id", "status", "failure_reason", "amount", "source", "bank_session")
        out = {k: payment[k] for k in keys}
        out["member_id"] = payment["member_id"]
        return out
