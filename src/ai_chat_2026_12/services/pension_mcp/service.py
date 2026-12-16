"""Pension service core: members, nominations and contribution records. No MCP or HTTP code here, so it is easy to test."""

from __future__ import annotations

import threading
from datetime import date
from typing import Any

from ai_chat_2026_12.pension import rules
from ai_chat_2026_12.pension.mock_data import fresh_members


class PensionService:
    """The pension service's logic: members, beneficiaries and contributions. No network code, so it is easy to test.
    All state is in memory.
    """

    def __init__(self, members: dict[str, dict[str, Any]] | None = None) -> None:
        self._lock = threading.Lock()
        self._members = members if members is not None else fresh_members()
        self._credited: dict[str, dict[str, Any]] = {}  # payment_id -> record (idempotent crediting)

    def reset(self) -> None:
        """Restore the starting demo data."""
        with self._lock:
            self._members = fresh_members()
            self._credited = {}

    # --- reads --------------------------------------------------------------------------------------------------
    def _member(self, member_id: str) -> dict[str, Any] | None:
        """The member's record, or None."""
        return self._members.get(member_id)

    @staticmethod
    def _not_found(member_id: str) -> dict[str, Any]:
        """The standard error reply for an unknown member id."""
        return {"error": "MEMBER_NOT_FOUND", "message": f"No member with ID {member_id}"}

    def get_overview(self, member_id: str) -> dict[str, Any]:
        """The member's overview: pot, yearly total, linked accounts, how recently details changed, flags."""
        m = self._member(member_id)
        if m is None:
            return self._not_found(member_id)
        accounts = m["linked_accounts"]
        return {
            "member_id": m["member_id"],
            "name": m["name"],
            "pension_id": m["pension_id"],
            "pot_value": m["pot_value"],
            "gross_contributions_this_tax_year": m["gross_contributions_this_tax_year"],
            "annual_limit": float(rules.ANNUAL_LIMIT_GROSS),
            "details_changed_days_ago": m["details_changed_days_ago"],
            "vulnerability_flag": m["vulnerability_flag"],
            "newest_account_linked_days_ago": min((a["linked_days_ago"] for a in accounts), default=None),
            "linked_accounts": [dict(a) for a in accounts],
        }

    def get_nominations(self, member_id: str) -> dict[str, Any]:
        """The member's current beneficiaries."""
        m = self._member(member_id)
        if m is None:
            return self._not_found(member_id)
        return {"member_id": member_id, "nominations": [dict(n) for n in m["nominations"]]}

    def allowance(self, member_id: str) -> dict[str, Any]:
        """Gross contributions so far this tax year (used by the payments service for the yearly limit)."""
        m = self._member(member_id)
        if m is None:
            return self._not_found(member_id)
        return {"member_id": member_id, "gross_ytd": m["gross_contributions_this_tax_year"]}

    # --- writes -------------------------------------------------------------------------------------------------
    def update_nominations(
        self, member_id: str, nominations: list[dict[str, Any]], today: date | None = None
    ) -> dict[str, Any]:
        """Replace the beneficiary list after server-side validation (BR-10 to BR-12)."""
        with self._lock:
            m = self._member(member_id)
            if m is None:
                return self._not_found(member_id)
            check = rules.validate_nomination(nominations, today)
            if not check["valid"]:
                return {"status": "rejected", "errors": check["errors"]}
            if check["needs_review"]:
                return {
                    "status": "needs_review",
                    "reason": "A beneficiary is under 18: a colleague must review trust or guardian arrangements.",
                }
            cleaned = [
                {
                    "name": str(n["name"]).strip(),
                    "relationship": str(n["relationship"]).strip().lower(),
                    "date_of_birth": str(n["date_of_birth"]),
                    "share_percent": int(n["share_percent"]),
                }
                for n in nominations
            ]
            m["nominations"] = cleaned
            return {"status": "updated", "member_id": member_id, "nominations": [dict(n) for n in cleaned]}

    @staticmethod
    def _same_nominations(a: list[dict[str, Any]], b: list[dict[str, Any]]) -> bool:
        """True if two beneficiary lists have the same people with the same shares (order ignored)."""

        def key(items: list[dict[str, Any]]) -> list[tuple[str, int]]:
            """A comparable form of a list: sorted (lower-case name, share) pairs."""
            return sorted((str(n["name"]).strip().lower(), int(n["share_percent"])) for n in items)

        return key(a) == key(b)

    def apply_reviewed_nominations(
        self,
        member_id: str,
        nominations: list[dict[str, Any]],
        expected_before: list[dict[str, Any]],
        reviewer: str,
        today: date | None = None,
    ) -> dict[str, Any]:
        """Apply a nomination change that a COLLEAGUE has reviewed and approved (the only way a beneficiary under 18
        can be added). Everything except the under-18 rule is still validated, and the change is refused if the
        member's nominations changed since the request was made. Not an agent tool."""
        with self._lock:
            m = self._member(member_id)
            if m is None:
                return self._not_found(member_id)
            if not str(reviewer).strip():
                return {"status": "rejected", "errors": ["A reviewer must be named."]}
            check = rules.validate_nomination(nominations, today)
            if not check["valid"]:
                return {"status": "rejected", "errors": check["errors"]}
            if not self._same_nominations(m["nominations"], expected_before):
                return {
                    "status": "conflict",
                    "message": "The member's nominations have changed since this request was made. Reject it and "
                    "ask the member to submit it again.",
                    "current": [dict(n) for n in m["nominations"]],
                }
            m["nominations"] = [
                {
                    "name": str(n["name"]).strip(),
                    "relationship": str(n["relationship"]).strip().lower(),
                    "date_of_birth": str(n["date_of_birth"]),
                    "share_percent": int(n["share_percent"]),
                }
                for n in nominations
            ]
            return {
                "status": "updated",
                "member_id": member_id,
                "reviewed_by": reviewer,
                "nominations": [dict(n) for n in m["nominations"]],
            }

    def contribution_completed(
        self, payment_id: str, member_id: str, net: float, relief: float, gross: float
    ) -> dict[str, Any]:
        """Credit a completed payment exactly once (BR-8). Called by the payments service, never by the agent."""
        with self._lock:
            if payment_id in self._credited:
                return {"status": "already_recorded", **self._credited[payment_id]}
            m = self._member(member_id)
            if m is None:
                return self._not_found(member_id)
            m["pot_value"] = float(rules.money(m["pot_value"]) + rules.money(gross))
            m["gross_contributions_this_tax_year"] = float(
                rules.money(m["gross_contributions_this_tax_year"]) + rules.money(gross)
            )
            record = {"payment_id": payment_id, "member_id": member_id, "net": net, "relief": relief, "gross": gross}
            self._credited[payment_id] = record
            return {"status": "recorded", **record}
