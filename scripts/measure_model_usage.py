"""Measure how much the pension assistant uses the language model for one scenario (default: S1).

Prints the reasoning cycles, tokens and tool calls of the PENSION ASSISTANT. It does not include the verification agent
(a separate process, one short call per risk check) or the embedding calls (one per rules search).

  poetry run python scripts/measure_model_usage.py        # needs the services and the model
"""

from __future__ import annotations

import time

import httpx
from run_scenarios import SCENARIOS, Member, converse

from ai_chat_2026_12.pension.agent import build_assistant, close_context, create_context
from ai_chat_2026_12.pension.knowledge import ensure_indexed, get_scheme_rag

KEY = "S1"
member_id, _member, messages, _verify = SCENARIOS[KEY]


def reset() -> None:
    """Restore the demo data in both services."""
    for url in ("http://127.0.0.1:8001", "http://127.0.0.1:8002"):
        httpx.post(f"{url}/internal/reset", timeout=10)


reset()
ensure_indexed()
ctx = create_context(member_id, get_scheme_rag())
try:
    agent = build_assistant(ctx)
    started = time.time()
    for text in messages:
        converse(agent, ctx, Member(), text)
    seconds = time.time() - started
    metrics = agent.event_loop_metrics
    usage = metrics.accumulated_usage
    calls = {name: tool.call_count for name, tool in metrics.tool_metrics.items()}
    cycles = metrics.cycle_count
    print(f"\n=== MODEL USAGE, scenario {KEY}, pension assistant only ===")
    print(f"reasoning cycles (model round trips): {cycles}")
    print(
        f"input tokens : {usage.get('inputTokens'):,}   (about {usage.get('inputTokens') // max(cycles, 1):,} per cycle)"
    )
    print(f"output tokens: {usage.get('outputTokens'):,}")
    print(f"total tokens : {usage.get('totalTokens'):,}")
    print(f"tool calls   : {sum(calls.values())}  {calls}")
    print(f"wall time    : {seconds:.0f} s")
finally:
    close_context(ctx)
    reset()  # leave clean demo data behind
