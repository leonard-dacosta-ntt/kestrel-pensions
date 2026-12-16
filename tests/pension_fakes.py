"""Test helpers: in-process stand-ins for the MCP clients, the model and Strands hook events."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

from strands.interrupt import Interrupt, InterruptException

from ai_chat_2026_12.pension.context import AssistantContext
from ai_chat_2026_12.services.payments_mcp.service import PaymentService
from ai_chat_2026_12.services.pension_mcp.service import PensionService


class FakeMCP:
    """Calls service methods directly but returns the same shape as a real MCP client."""

    def __init__(self, handlers: dict[str, Any]) -> None:
        self.handlers = handlers

    def call_tool_sync(self, tool_use_id: str, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        result = self.handlers[name](**(arguments or {}))
        return {"status": "success", "toolUseId": tool_use_id, "content": [{"text": json.dumps(result)}]}


class FakeRag:
    def search_text(self, query: str) -> str:
        return f"[Page 1] fake rules text for: {query}"


class FakeBeforeEvent:
    """Mimics BeforeToolCallEvent: scripted interrupt answers, writable tool_use and cancel_tool."""

    def __init__(self, name: str, tool_input: dict[str, Any], answers: dict[str, Any] | None = None) -> None:
        self.tool_use = {"name": name, "input": tool_input, "toolUseId": "tu-1"}
        self.cancel_tool: bool | str = False
        self.answers = answers or {}
        self.interrupts: list[tuple[str, Any]] = []

    def interrupt(self, name: str, reason: Any = None, response: Any = None) -> Any:
        self.interrupts.append((name, reason))
        if name in self.answers:
            return self.answers[name]
        raise InterruptException(Interrupt(id=f"i-{name}", name=name, reason=reason))


class FakeAfterEvent:
    def __init__(
        self, name: str, tool_input: dict[str, Any], result: dict[str, Any], cancel_message: str | None = None
    ):
        self.tool_use = {"name": name, "input": tool_input, "toolUseId": "tu-1"}
        self.result = result
        self.cancel_message = cancel_message


def ok_result(data: dict[str, Any]) -> dict[str, Any]:
    return {"status": "success", "toolUseId": "tu-1", "content": [{"text": json.dumps(data)}]}


def make_ctx(member_id: str = "M-001") -> tuple[AssistantContext, PensionService, PaymentService]:
    pension = PensionService()
    payments = PaymentService(
        allowance_lookup=lambda m: pension.allowance(m)["gross_ytd"],
        notify=lambda p: pension.contribution_completed(**p),
    )
    ctx = AssistantContext(
        member_id=member_id,
        pension=FakeMCP(
            {
                "get_pension_overview": pension.get_overview,
                "get_nominations": pension.get_nominations,
                "update_nominations": pension.update_nominations,
            }
        ),
        payments=FakeMCP(
            {"create_payment": payments.create_payment, "get_payment_status": payments.get_payment_status}
        ),
        rag=FakeRag(),
        verifier=None,  # type: ignore[arg-type]
    )
    return ctx, pension, payments


def verified(
    ctx: AssistantContext, *, action: str = "proceed", net: float = 3000.0, replaces: bool = False, level: str = "low"
) -> None:
    ctx.verification = {
        "score": 0,
        "level": level,
        "factors": [],
        "vulnerability": False,
        "action": action,
        "member_id": ctx.member_id,
        "net_amount": net,
        "replaces_all": replaces,
    }


NS = SimpleNamespace


class FakeResult:
    def __init__(self, stop_reason: str, text: str = "", interrupts=None) -> None:
        self.stop_reason = stop_reason
        self.interrupts = interrupts or []
        self._text = text

    def __str__(self) -> str:
        return self._text


class FakeAgent:
    """A scripted stand-in for the assistant: each call returns the next scripted result and records its input."""

    def __init__(self, script: list[tuple]) -> None:
        self.script = list(script)
        self.calls: list = []

    def __call__(self, agent_input):
        self.calls.append(agent_input)
        step = self.script.pop(0) if self.script else ("end", "(no more script)")
        if step[0] == "interrupt":
            _, name, reason = step
            return FakeResult("interrupt", "", [NS(id="i-1", name=name, reason=reason)])
        return FakeResult("end_turn", step[1])


BUILT: list[int] = []  # counts assistants built by a scripted page (the page script re-runs on every interaction)
