"""The assistant keeps its memory: across a rebuild after a failure, and when the chat gets long."""

from ai_chat_2026_12.pension.agent import settled_history


def _say(role, text):
    return {"role": role, "content": [{"text": text}]}


def _call(name):
    return {"role": "assistant", "content": [{"toolUse": {"toolUseId": "t1", "name": name, "input": {}}}]}


def _result():
    return {
        "role": "user",
        "content": [{"toolResult": {"toolUseId": "t1", "status": "success", "content": [{"text": "{}"}]}}],
    }


def test_a_finished_conversation_is_kept_whole():
    done = [_say("user", "hi"), _say("assistant", "Hello")]
    assert settled_history(done) == done


def test_an_unfinished_step_is_dropped_but_earlier_turns_are_kept():
    earlier = [_say("user", "hi"), _say("assistant", "Hello")]
    for tail in (
        [_say("user", "pay 500")],
        [_say("user", "pay 500"), _call("create_payment")],
        [_say("user", "pay 500"), _call("create_payment"), _result()],
    ):
        assert settled_history([*earlier, *tail]) == earlier


def test_nothing_or_nothing_complete_gives_an_empty_history():
    assert settled_history(None) == [] and settled_history([_say("user", "hi")]) == []


def test_the_rebuilt_assistant_starts_with_the_old_conversation():
    from ai_chat_2026_12.pension import agent as agent_module

    captured = {}

    class Spy:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    class Client:
        def list_tools_sync(self):
            return []

    class Ctx:
        pension = payments = Client()

    original = agent_module.Agent, agent_module.make_local_tools, agent_module.build_model, agent_module.PensionGuard
    agent_module.Agent, agent_module.make_local_tools = Spy, lambda ctx: []
    agent_module.build_model, agent_module.PensionGuard = lambda **kw: None, lambda ctx: None
    try:
        agent_module.build_assistant(Ctx(), [_say("user", "hi"), _say("assistant", "Hello"), _say("user", "pay")])
    finally:
        agent_module.Agent, agent_module.make_local_tools, agent_module.build_model, agent_module.PensionGuard = (
            original
        )
    assert [m["content"][0]["text"] for m in captured["messages"]] == ["hi", "Hello"]
    assert type(captured["conversation_manager"]).__name__ == "SummarizingConversationManager"
