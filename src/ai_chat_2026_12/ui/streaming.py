"""Show an agent's work as it happens: the words as they are written, and which step it is on.

Strands streams events from an async generator, but a Streamlit page is plain synchronous code. `stream_events` is the
bridge: a helper thread runs the agent and hands each event over through a queue.
"""

from __future__ import annotations

import asyncio
import json
import queue
import threading
from collections.abc import Callable, Iterator
from typing import Any

import streamlit as st

_DONE = object()

# What the member sees while a tool runs. Names not listed fall back to a generic line, never a raw tool name.
TOOL_LABELS = {
    "search_rules": "Checking the scheme rules…",
    "calculate_contribution": "Working out the numbers…",
    "validate_nomination": "Checking the beneficiaries…",
    "assess_risk": "Running a safety check…",
    "get_pension_overview": "Looking up your pension…",
    "get_nominations": "Looking up your beneficiaries…",
    "create_payment": "Preparing your payment…",
    "get_payment_status": "Checking your payment…",
    "update_nominations": "Preparing your beneficiary change…",
    "create_case": "Passing this to a colleague…",
    "list_my_requests": "Looking up your requests…",
}
GENERIC_STEP = "Working on it…"


def stream_events(agent: Any, agent_input: Any) -> Iterator[dict[str, Any]]:
    """Yield the agent's events one by one, as they arrive. An agent without `stream_async` is run in one go.

    A failure inside the agent is raised here, in the caller's thread, so the page's error handling still applies.
    """
    if not hasattr(agent, "stream_async"):
        yield {"result": agent(agent_input)}
        return

    events: queue.Queue = queue.Queue()

    async def pump() -> None:
        async for event in agent.stream_async(agent_input):
            events.put(event)

    def work() -> None:
        try:
            asyncio.run(pump())
        except BaseException as exc:  # handed to the caller, which re-raises it
            events.put(exc)
        finally:
            events.put(_DONE)

    threading.Thread(target=work, daemon=True).start()
    while (item := events.get()) is not _DONE:
        if isinstance(item, BaseException):
            raise item
        yield item


def step_label(event: dict[str, Any]) -> str | None:
    """The plain-words step a tool event stands for, or None when the event is not about a tool."""
    tool = event.get("current_tool_use")
    if not tool or not tool.get("name"):
        return None
    return TOOL_LABELS.get(tool["name"], GENERIC_STEP)


MAX_SHOWN = 600  # characters of one tool input or result kept for display


def _short(value: Any) -> str:
    """A tool input or result as readable text, cut to a sensible length."""
    if isinstance(value, str):
        text = value
    else:
        try:
            text = json.dumps(value, ensure_ascii=False, default=str)
        except TypeError, ValueError:
            text = str(value)
    return text if len(text) <= MAX_SHOWN else text[:MAX_SHOWN] + "…"


def tool_calls_in(event: dict[str, Any]) -> list[dict[str, Any]]:
    """Tool calls started or finished by a whole-message event: [{'id','name','input'}] or [{'id','result','status'}]."""
    message = event.get("message")
    if not isinstance(message, dict):
        return []
    found = []
    for block in message.get("content") or []:
        if not isinstance(block, dict):
            continue
        if "toolUse" in block:
            use = block["toolUse"]
            found.append({"id": use.get("toolUseId"), "name": use.get("name"), "input": _short(use.get("input"))})
        elif "toolResult" in block:
            res = block["toolResult"]
            texts = [c.get("text", "") for c in res.get("content") or [] if isinstance(c, dict)]
            found.append({"id": res.get("toolUseId"), "result": _short("\n".join(texts)), "status": res.get("status")})
    return found


def merge_call(calls: list[dict[str, Any]], update: dict[str, Any]) -> dict[str, Any] | None:
    """Add a started call, or attach a result to the call with the same id. Returns the call that changed.

    A result whose call is not in this run (a paused confirmation resumed from an earlier run) is ignored: returns None.
    """
    for call in calls:
        if call["id"] == update["id"]:
            call.update(update)
            return call
    if "name" not in update:
        return None
    call = dict(update)
    calls.append(call)
    return call


def stream_reply(
    agent: Any,
    agent_input: Any,
    on_step: Callable[[str], None] | None = None,
    on_call: Callable[[dict[str, Any]], None] | None = None,
    on_thought: Callable[[str], None] | None = None,
) -> tuple[Any, list[dict[str, Any]]]:
    """Run the agent and draw its words as they arrive. Returns (final result, the tool calls made).

    `on_step` is told the plain label of each tool step as it starts; `on_call` is told each tool call (name, input,
    later its result) as it starts and again when it finishes. `on_thought` is given each piece of the model's own
    summary of its thinking. Must be called inside the container where the words
    should appear.
    """
    holder: dict[str, Any] = {}
    calls: list[dict[str, Any]] = []

    def words() -> Iterator[str]:
        for event in stream_events(agent, agent_input):
            if "result" in event:
                holder["result"] = event["result"]
                continue
            if isinstance(event.get("reasoningText"), str):
                if on_thought:
                    on_thought(event["reasoningText"])
                continue
            started = event.get("current_tool_use") or {}
            updates = tool_calls_in(event)
            if started.get("name") and started.get("toolUseId"):  # show the call the moment the model names it
                updates.append({"id": started["toolUseId"], "name": started["name"], "input": ""})
            for update in updates:
                call = merge_call(calls, update)
                if call and on_call:
                    on_call(call)
            if (label := step_label(event)) and on_step:
                on_step(label)
            elif isinstance(event.get("data"), str):
                yield event["data"]

    st.write_stream(words)
    return holder.get("result"), calls
