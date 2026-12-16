"""Streaming: words and steps arrive as they happen, errors still reach the page, and the page keeps its behaviour."""

import pytest
from streamlit.testing.v1 import AppTest

from ai_chat_2026_12.ui.streaming import GENERIC_STEP, TOOL_LABELS, step_label, stream_events
from tests.pension_fakes import FakeAgent, FakeStreamingAgent
from tests.test_pension_ui import reset_services


def test_streaming_agent_events_arrive_in_order_ending_with_the_result():
    events = list(stream_events(FakeStreamingAgent([("end", "Hello there")]), "hi"))
    assert [e["data"] for e in events if "data" in e] == ["Hello ", "there "]
    assert "result" in events[-1]


def test_an_agent_without_streaming_is_run_in_one_go():
    events = list(stream_events(FakeAgent([("end", "Hi")]), "hi"))
    assert len(events) == 1 and events[0]["result"].stop_reason == "end_turn"


def test_a_failure_inside_the_agent_is_raised_to_the_caller():
    class Broken:
        async def stream_async(self, agent_input):
            raise RuntimeError("model down")
            yield  # pragma: no cover

    with pytest.raises(RuntimeError, match="model down"):
        list(stream_events(Broken(), "hi"))


def test_step_labels_are_plain_words_never_tool_names():
    assert step_label({"current_tool_use": {"name": "search_rules"}}) == TOOL_LABELS["search_rules"]
    assert step_label({"current_tool_use": {"name": "something_new"}}) == GENERIC_STEP
    assert step_label({"data": "text"}) is None
    assert all("_" not in label for label in TOOL_LABELS.values())


def test_the_page_shows_a_streamed_reply():
    script = (
        "from ai_chat_2026_12.ui import pension_page\n"
        "from tests.pension_fakes import FakeStreamingAgent\n"
        "pension_page.build_assistant = lambda ctx: FakeStreamingAgent([('end', 'Streamed answer')] * 3)\n"
        "pension_page.render()\n"
    )
    reset_services()
    at = AppTest.from_string(script, default_timeout=60).run()
    at.chat_input[0].set_value("hello").run()
    assert not at.exception
    assert any(
        m["content"].strip() == "Streamed answer"
        for m in at.session_state["pension_messages"]
        if m["role"] == "assistant"
    )


def test_tool_calls_are_captured_with_their_results_and_kept_on_the_message():
    from ai_chat_2026_12.ui.streaming import merge_call, tool_calls_in

    calls: list[dict] = []
    for event in [
        {"message": {"content": [{"toolUse": {"toolUseId": "a", "name": "t", "input": {"x": 1}}}]}},
        {
            "message": {
                "content": [{"toolResult": {"toolUseId": "a", "status": "success", "content": [{"text": "ok"}]}}]
            }
        },
    ]:
        for update in tool_calls_in(event):
            merge_call(calls, update)
    assert calls == [{"id": "a", "name": "t", "input": '{"x": 1}', "result": "ok", "status": "success"}]


def test_the_page_keeps_tool_calls_with_the_reply():
    script = (
        "from ai_chat_2026_12.ui import pension_page\n"
        "from tests.pension_fakes import FakeStreamingAgent\n"
        "pension_page.build_assistant = lambda ctx: FakeStreamingAgent([('end', 'Answer')] * 3)\n"
        "pension_page.render()\n"
    )
    reset_services()
    at = AppTest.from_string(script, default_timeout=60).run()
    at.chat_input[0].set_value("hello").run()
    assert not at.exception
    reply = [m for m in at.session_state["pension_messages"] if m["role"] == "assistant"][-1]
    assert reply["tools"][0]["name"] == "search_rules" and reply["tools"][0]["result"] == "Limit is 40,000"


def test_reasoning_summary_is_requested_only_when_asked_for(monkeypatch):
    from ai_chat_2026_12.pension.models import build_model

    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "x")
    assert "reasoning" not in str(build_model().get_config())
    assert "summary" in str(build_model(show_reasoning=True).get_config())


def test_thinking_pieces_and_early_tool_names_reach_the_page_callbacks():
    from ai_chat_2026_12.ui.streaming import stream_reply

    class Agent:
        async def stream_async(self, agent_input):
            yield {"reasoningText": "Checking "}
            yield {"reasoningText": "the limit."}
            yield {"current_tool_use": {"toolUseId": "a", "name": "search_rules", "input": ""}}
            yield {"data": "Done"}
            yield {"result": object()}

    thoughts, seen = [], []
    stream_reply(Agent(), "hi", on_call=lambda c: seen.append(c["name"]), on_thought=thoughts.append)
    assert "".join(thoughts) == "Checking the limit." and seen == ["search_rules"]
