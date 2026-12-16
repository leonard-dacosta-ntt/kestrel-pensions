"""Show an agent's work as it happens: the words as they are written, and which step it is on.

Strands streams events from an async generator, but a Streamlit page is plain synchronous code. `stream_events` is the
bridge: a helper thread runs the agent and hands each event over through a queue.
"""

from __future__ import annotations

import asyncio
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


def stream_reply(agent: Any, agent_input: Any, on_step: Callable[[str], None] | None = None) -> tuple[Any, str]:
    """Run the agent and draw its words as they arrive. Returns (final result, the words streamed).

    `on_step` is told the label of each tool step as it starts. Must be called inside the container where the words
    should appear.
    """
    holder: dict[str, Any] = {}

    def words() -> Iterator[str]:
        for event in stream_events(agent, agent_input):
            if "result" in event:
                holder["result"] = event["result"]
            elif (label := step_label(event)) and on_step:
                on_step(label)
            elif isinstance(event.get("data"), str):
                yield event["data"]

    streamed = st.write_stream(words)
    return holder.get("result"), streamed if isinstance(streamed, str) else ""
