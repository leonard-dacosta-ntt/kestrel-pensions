"""In-memory audit log, activity trail and colleague case queue for the demo."""

from __future__ import annotations

import threading
from datetime import UTC, datetime
from typing import Any


def _now() -> str:
    """The current time in UTC as text, e.g. 2026-12-15T10:42:11Z."""
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class AuditLog:
    """Every proposal, confirmation, payment event and escalation, in order."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: list[dict[str, Any]] = []

    def add(self, member_id: str, action: str, note: str = "", **details: Any) -> None:
        """Record one event: whose, what happened, and any details. Events are only ever appended, never changed."""
        with self._lock:
            self._events.append(
                {"timestamp": _now(), "member_id": member_id, "action": action, "details": details, "note": note}
            )

    def events(self) -> list[dict[str, Any]]:
        """A copy of all events, oldest first."""
        with self._lock:
            return list(self._events)

    def actions(self) -> list[str]:
        """Just the action names, in order. Handy in tests."""
        return [e["action"] for e in self.events()]

    def clear(self) -> None:
        """Remove all events (used by Reset demo data)."""
        with self._lock:
            self._events.clear()


class ActivityLog:
    """What the assistant did, step by step, with the source of each step (RAG, MCP, A2A, local, HITL)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._items: list[dict[str, Any]] = []

    def add(
        self, source: str, name: str, args: str = "", result: str = "", blocked: bool = False, detail: str = ""
    ) -> None:
        """Record one step the assistant took: its source (RAG, MCP, A2A, local or HITL), a short form of the arguments
        and result, whether it was blocked, and optionally the full text (such as the retrieved rules).
        """
        with self._lock:
            self._items.append(
                {
                    "time": _now(),
                    "source": source,
                    "name": name,
                    "args": args,
                    "result": result,
                    "blocked": blocked,
                    "detail": detail,
                }
            )

    def items(self) -> list[dict[str, Any]]:
        """A copy of all steps, oldest first."""
        with self._lock:
            return list(self._items)

    def clear(self) -> None:
        """Remove all steps (used by Reset demo data)."""
        with self._lock:
            self._items.clear()


CASE_TYPES = ("escalation", "vulnerability", "minor_beneficiary", "adviser_request")
OPEN_STATUSES = ("open", "acknowledged")  # still waiting for a decision
FINAL_STATUSES = ("approved", "rejected", "resolved", "superseded")


class CaseQueue:
    """Cases handed to a colleague. Shared by every browser session in the process (see ui/pension_state.py)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cases: list[dict[str, Any]] = []

    def add(
        self,
        case_type: str,
        member_id: str,
        member_name: str,
        reason: str,
        summary: str,
        factors: list[str] | None = None,
        vulnerability: bool = False,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Create a case. A new open case of the same type for the same member supersedes the earlier open one."""
        with self._lock:
            for older in self._cases:
                if older["member_id"] == member_id and older["type"] == case_type and older["status"] in OPEN_STATUSES:
                    older["status"] = "superseded"
                    older["decision_note"] = "Replaced by a newer request from the member."
            case = {
                "case_id": f"C-{len(self._cases) + 1:03d}",
                "created": _now(),
                "type": case_type,
                "member_id": member_id,
                "member_name": member_name,
                "reason": reason,
                "summary": summary,
                "factors": list(factors or []),
                "vulnerability": vulnerability,
                "payload": payload,
                "status": "open",
                "decided_by": None,
                "decided_at": None,
                "decision_note": "",
            }
            self._cases.append(case)
            return dict(case)

    def cases(self) -> list[dict[str, Any]]:
        """A copy of every case."""
        with self._lock:
            return [dict(c) for c in self._cases]

    def get(self, case_id: str) -> dict[str, Any] | None:
        """One case by its id, or None."""
        with self._lock:
            return next((dict(c) for c in self._cases if c["case_id"] == case_id), None)

    def unread_count(self) -> int:
        """How many cases are still unread: raised by the assistant and not yet acknowledged or decided by a colleague.

        This is the number shown on the Case queue menu item. A case stops being unread the moment a colleague
        acknowledges it (even though it then stays open until someone decides it).
        """
        with self._lock:
            return sum(1 for c in self._cases if c["status"] == "open")

    def for_member(self, member_id: str) -> list[dict[str, Any]]:
        """A member's cases, except any replaced by a newer request: what the member sees as 'Your requests'."""
        return [c for c in self.cases() if c["member_id"] == member_id and c["status"] != "superseded"]

    @staticmethod
    def _is_requester(case: dict[str, Any], by: str | None) -> bool:
        """A member can never act on their own case (four eyes): refuse a reviewer who is the requester."""
        who = (by or "").strip().lower()
        return not who or who == str(case["member_name"]).strip().lower() or who == str(case["member_id"]).lower()

    def acknowledge(self, case_id: str, by: str | None = None) -> bool:
        """A colleague marks a case as being looked at. It stays open until someone decides it."""
        with self._lock:
            for c in self._cases:
                if c["case_id"] == case_id and c["status"] == "open" and not self._is_requester(c, by):
                    c["status"] = "acknowledged"
                    c["decided_by"] = by
                    return True
            return False

    def decide(self, case_id: str, status: str, by: str, note: str = "") -> bool:
        """Record a colleague's decision (approved, rejected or resolved). Only a case still open can be decided."""
        if status not in ("approved", "rejected", "resolved"):
            raise ValueError(f"not a decision: {status}")
        with self._lock:
            for c in self._cases:
                if c["case_id"] == case_id and c["status"] in OPEN_STATUSES and not self._is_requester(c, by):
                    c["status"] = status
                    c["decided_by"] = by
                    c["decided_at"] = _now()
                    c["decision_note"] = note
                    return True
            return False

    def clear(self) -> None:
        """Remove all cases (used by Reset demo data)."""
        with self._lock:
            self._cases.clear()
