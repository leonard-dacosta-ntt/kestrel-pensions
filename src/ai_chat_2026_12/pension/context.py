"""Per-session state and service access for the pension assistant."""

from __future__ import annotations

import json
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from ai_chat_2026_12.pension.audit import ActivityLog, AuditLog, CaseQueue
from ai_chat_2026_12.rag.service import RagService


class ToolClient(Protocol):
    """The part of an MCP client we use (real: strands MCPClient; tests: a fake)."""

    def call_tool_sync(self, tool_use_id: str, name: str, arguments: dict[str, Any] | None = None) -> Any:
        """Call one tool by name and return the raw MCP result."""
        ...


def parse_tool_result(result: Any) -> dict[str, Any]:
    """Turn an MCP tool result into a dict (errors become {'error': ...})."""
    try:
        text = result["content"][0]["text"]
    except KeyError, IndexError, TypeError:
        return {"error": "BAD_RESULT", "message": "The service returned an unreadable result."}
    if result.get("status") != "success":
        return {"error": "TOOL_ERROR", "message": text}
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return {"error": "BAD_RESULT", "message": text[:200]}
    return parsed if isinstance(parsed, dict) else {"result": parsed}


@dataclass
class AssistantContext:
    """Everything the tools and the guard hook need. One per signed-in conversation."""

    member_id: str
    pension: ToolClient
    payments: ToolClient
    rag: RagService
    verifier: Callable[[str], Awaitable[str]]  # sends text to the verification agent (A2A), returns its text reply
    audit: AuditLog = field(default_factory=AuditLog)
    activity: ActivityLog = field(default_factory=ActivityLog)
    cases: CaseQueue = field(default_factory=CaseQueue)
    verification: dict[str, Any] | None = None  # latest verification result for this request
    pending_bank: dict[str, Any] | None = None  # payment waiting for the member at the (mock) bank
    last_edit: dict[str, Any] | None = None  # set when the member edits an amount at confirmation
    _recorded_final: set[str] = field(default_factory=set)

    def call(self, client: ToolClient, tool: str, **arguments: Any) -> dict[str, Any]:
        """Call a tool on a service and return its JSON result as a dict (errors become {'error': ...})."""
        return parse_tool_result(client.call_tool_sync(f"ctx-{uuid.uuid4().hex[:8]}", tool, arguments))

    def overview(self) -> dict[str, Any]:
        """The signed-in member's pension overview, from the pension service (over MCP)."""
        return self.call(self.pension, "get_pension_overview", member_id=self.member_id)

    def current_nominations(self) -> list[dict[str, Any]]:
        """The member's current beneficiaries, from the pension service (over MCP)."""
        return self.call(self.pension, "get_nominations", member_id=self.member_id).get("nominations", [])

    def member_name(self) -> str:
        """The member's name, falling back to their id if the service is unavailable."""
        return self.overview().get("name", self.member_id)
