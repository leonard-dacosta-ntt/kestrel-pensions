"""Headless UI tests (Streamlit AppTest). The assistant is a scripted fake, so no model is called; the three services
must be running (skipped otherwise)."""

import httpx
import pytest
from streamlit.testing.v1 import AppTest

SERVICES = ("http://127.0.0.1:8001/health", "http://127.0.0.1:8002/health")


def _up() -> bool:
    """True if the services these tests need are running."""
    try:
        return all(httpx.get(u, timeout=1).status_code == 200 for u in SERVICES)
    except httpx.HTTPError:
        return False


pytestmark = pytest.mark.skipif(not _up(), reason="demo services are not running")

PAYMENT_REASON = {
    "member": "Alex Morgan",
    "source_account_id": "A-4821",
    "source": "Current ••4821",
    "net_amount": 3000.0,
    "relief": 750.0,
    "gross": 3750.0,
    "annual_total_after": 8750.0,
    "annual_limit": 40000.0,
    "max_payable_net": 10000.0,
    "verification_level": "low",
    "verification_factors": [],
    "citation": "Scheme rules, p. 1",
}
NOMINATION_REASON = {
    "member": "Alex Morgan",
    "before": [{"name": "Sam Morgan", "relationship": "sibling", "date_of_birth": "1988-07-21", "share_percent": 100}],
    "after": [
        {"name": "Taylor Morgan", "relationship": "spouse", "date_of_birth": "1986-03-03", "share_percent": 60},
        {"name": "Sam Morgan", "relationship": "sibling", "date_of_birth": "1988-07-21", "share_percent": 40},
    ],
    "note": "A nomination is an expression of wish: the scheme administrator keeps the final decision.",
    "verification_level": "low",
    "verification_factors": [],
    "citation": "Scheme rules, p. 2",
}


def make_app(reason_name: str = "confirm_payment") -> AppTest:
    """A page script whose assistant is a scripted fake that asks for the given confirmation."""
    fake_src = f"""
from tests.pension_fakes import FakeAgent
from tests.test_pension_ui import PAYMENT_REASON, NOMINATION_REASON
from ai_chat_2026_12.ui import pension_page
reason = {"PAYMENT_REASON" if reason_name == "confirm_payment" else "NOMINATION_REASON"}
pension_page.build_assistant = lambda ctx: FakeAgent([("interrupt", "{reason_name}", reason), ("end", "All done.")])
pension_page.render()
"""
    return AppTest.from_string(fake_src, default_timeout=60)


def start(at: AppTest) -> AppTest:
    """Reset the services, load the page and send a first message."""
    httpx.post("http://127.0.0.1:8001/internal/reset")
    httpx.post("http://127.0.0.1:8002/internal/reset")
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    at.chat_input[0].set_value("Please pay in 3000.").run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def agent_of(at: AppTest):
    """The assistant object the page is using."""
    return at.session_state["pension_agent"]


def headings(at: AppTest) -> list[str]:
    """The sub-headings currently on the page (e.g. 'Confirm your payment')."""
    return [s.value for s in at.subheader]


def _clear_shared_conversations() -> None:
    """Conversations are kept in a process-wide store so a refresh resumes them; tests must start from nothing."""
    from ai_chat_2026_12.ui import pension_page

    store = pension_page._store()
    for bundle in store["sessions"].values():
        pension_page.close_context(bundle["pension_ctx"])
    store["sessions"].clear()
    store["active"] = None


@pytest.fixture(autouse=True)
def undo_page_patches():
    """AppTest runs the page in this process, so patches made by a scripted page would leak into later tests."""
    from ai_chat_2026_12.ui import pension_page

    saved = (pension_page.SERVICES, pension_page.build_assistant)
    _clear_shared_conversations()
    yield
    pension_page.SERVICES, pension_page.build_assistant = saved
    _clear_shared_conversations()


def reset_services() -> None:
    """Restore the demo data in both services."""
    httpx.post("http://127.0.0.1:8001/internal/reset")
    httpx.post("http://127.0.0.1:8002/internal/reset")


def test_page_shows_the_members_pension_and_quick_start_buttons():
    reset_services()
    at = AppTest.from_string(
        "from ai_chat_2026_12.ui import pension_page\npension_page.render()", default_timeout=60
    ).run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("Pot value" == m.label for m in at.metric)
    assert next(m for m in at.metric if m.label == "Pot value").value == "£48,250.00"
    labels = [b.label for b in at.button]
    assert "Make a one-off contribution" in labels and "Update beneficiaries" in labels


def test_payment_card_is_built_from_the_real_arguments_and_blocks_typing():
    at = start(make_app("confirm_payment"))
    assert "Confirm your payment" in headings(at)
    values = {m.label: m.value for m in at.metric}
    assert values["You pay"] == "£3,000.00" and values["Added by the scheme"] == "£750.00"
    assert values["Total into your pension"] == "£3,750.00"
    assert at.chat_input[0].disabled


def test_confirm_resumes_the_run_with_a_confirm_decision():
    at = start(make_app("confirm_payment"))
    at.button(key="card-i-1-confirm").click().run()
    assert not at.exception, [e.value for e in at.exception]
    calls = agent_of(at).calls
    assert calls[-1] == [{"interruptResponse": {"interruptId": "i-1", "response": {"decision": "confirm"}}}]
    assert "Confirm your payment" not in headings(at)
    assert any("All done." in m.value for m in at.chat_message[-1].markdown)


def test_cancel_sends_a_cancel_decision():
    at = start(make_app("confirm_payment"))
    at.button(key="card-i-1-cancel").click().run()
    assert agent_of(at).calls[-1][0]["interruptResponse"]["response"] == {"decision": "cancel"}


def test_edit_amount_is_validated_live_and_sent_when_valid():
    at = start(make_app("confirm_payment"))
    at.button(key="card-i-1-edit-btn").click().run()
    at.number_input(key="card-i-1-amount").set_value(50.0).run()
    assert at.button(key="card-i-1-confirm-edit").disabled, "an amount below the minimum must not be confirmable"
    assert any("minimum" in e.value.lower() for e in at.error)
    at.number_input(key="card-i-1-amount").set_value(2500.0).run()
    assert not at.button(key="card-i-1-confirm-edit").disabled
    at.button(key="card-i-1-confirm-edit").click().run()
    assert agent_of(at).calls[-1][0]["interruptResponse"]["response"] == {"decision": "edit", "amount": 2500.0}


def test_amount_above_the_per_payment_maximum_cannot_be_confirmed():
    at = start(make_app("confirm_payment"))
    at.button(key="card-i-1-edit-btn").click().run()
    at.number_input(key="card-i-1-amount").set_value(10000.01).run()
    assert at.button(key="card-i-1-confirm-edit").disabled
    assert any("maximum" in e.value.lower() for e in at.error)


def test_nomination_card_shows_before_and_after():
    at = start(make_app("confirm_nomination"))
    assert "Confirm your beneficiaries" in headings(at)
    tables = [t.value for t in at.table]
    flat = str(tables)
    assert "Sam Morgan" in flat and "Taylor Morgan" in flat and "60%" in flat and "40%" in flat
    assert any("expression of wish" in i.value for i in at.info)
    at.button(key="card-i-1-confirm").click().run()
    assert agent_of(at).calls[-1][0]["interruptResponse"]["response"] == {"decision": "confirm"}


def test_the_mock_bank_panel_sends_the_decision_and_tells_the_assistant():
    at = AppTest.from_string(
        "from tests.pension_fakes import FakeAgent\n"
        "from ai_chat_2026_12.ui import pension_page\n"
        "pension_page.build_assistant = lambda ctx: FakeAgent([('end', 'Welcome back.')])\n"
        "pension_page.render()",
        default_timeout=60,
    )
    at.run()
    ctx = at.session_state["pension_ctx"]
    ctx.pending_bank = {"payment_id": "P-9999", "bank_session": "S-9999", "amount": 2000.0, "source": "Current ••4821"}
    at.run()
    assert any("SIMULATION" in c.value for c in at.caption)
    at.button(key="bank-P-9999-abandon").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert agent_of(at).calls[-1] == "I have finished at my bank."
    assert any("Welcome back." in m.value for m in at.chat_message[-1].markdown)


def test_clear_conversation_starts_a_fresh_chat_but_keeps_the_audit_trail():
    at = start(make_app("confirm_payment"))
    assert len(at.session_state["pension_messages"]) >= 1
    first_agent = agent_of(at)
    at.button[next(i for i, b in enumerate(at.button) if b.label == "Clear conversation")].click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["pension_messages"] == [] and at.session_state["pension_pending"] == []
    assert agent_of(at) is not first_agent  # a new assistant means fresh memory
    assert "Confirm your payment" not in headings(at)


def test_a_second_click_cannot_resume_the_run_again():
    """After a decision the card is gone and no further resume is sent, however many times the page re-runs."""
    at = start(make_app("confirm_payment"))
    at.button(key="card-i-1-confirm").click().run()
    calls_after_first = len(agent_of(at).calls)
    assert not [b for b in at.button if b.key and b.key.startswith("card-")], "the card must be gone"
    at.run()
    at.run()
    assert len(agent_of(at).calls) == calls_after_first


def test_activity_panel_shows_the_retrieved_rules_text():
    at = AppTest.from_string(
        "from ai_chat_2026_12.ui import pension_page\n"
        "from ai_chat_2026_12.ui.pension_state import get_logs\n"
        "get_logs()['activity'].add('RAG', 'search_rules', 'limits', '[Page 1] ...', detail='[Page 1] You can pay between £100 and £10,000.')\n"
        "pension_page.render()",
        default_timeout=60,
    ).run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("search_rules" in m.value for m in at.markdown)
    assert any("£100 and £10,000" in t.value for t in at.text)


def test_a_stopped_service_is_reported_and_nothing_is_started():
    at = AppTest.from_string(
        "from ai_chat_2026_12.ui import pension_page\n"
        "pension_page.SERVICES = {'Pension service': 'http://127.0.0.1:9/health'}\n"
        "pension_page.render()",
        default_timeout=60,
    ).run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("Not running" in e.value and "run_demo.sh" in e.value for e in at.error)
    assert "pension_ctx" not in at.session_state


# ---- colleague workflow ---------------------------------------------------------------------------------------------
MINOR = [
    {"name": "Sam Morgan", "relationship": "sibling", "date_of_birth": "1988-07-21", "share_percent": 90},
    {"name": "Kit Morgan", "relationship": "child", "date_of_birth": "2014-03-14", "share_percent": 10},
]
BEFORE = [{"name": "Sam Morgan", "relationship": "sibling", "date_of_birth": "1988-07-21", "share_percent": 100}]

COLLEAGUE_PAGE = "from ai_chat_2026_12.ui import colleague_page\ncolleague_page.render()"


def raise_case(case_type="minor_beneficiary", payload=True, member=("M-001", "Alex Morgan")):
    """Put one case in the shared queue and return it."""
    from ai_chat_2026_12.ui.pension_state import clear_logs, get_logs

    clear_logs()
    return get_logs()["cases"].add(
        case_type,
        member[0],
        member[1],
        "needs review",
        "wants to add Kit",
        factors=[],
        payload={"proposed": MINOR, "before": BEFORE} if payload else None,
    )


def names(member_id="M-001"):
    """The member's beneficiaries right now, as {name: share}."""
    r = httpx.get(f"http://127.0.0.1:8001/internal/nominations/{member_id}").json()
    return {n["name"]: n["share_percent"] for n in r["nominations"]}


def test_a_colleague_can_acknowledge_but_the_case_stays_open():
    reset_services()
    case = raise_case()
    at = AppTest.from_string(COLLEAGUE_PAGE, default_timeout=60).run()
    assert not at.exception, [e.value for e in at.exception]
    assert next(m for m in at.metric if m.label == "Waiting for a decision").value == "1"
    at.button(key=f"ack-{case['case_id']}").click().run()
    from ai_chat_2026_12.ui.pension_state import get_logs

    c = get_logs()["cases"].get(case["case_id"])
    assert c["status"] == "acknowledged" and c["decided_by"] == "Drew Reviewer"
    assert names() == {"Sam Morgan": 100}, "acknowledging must not change anything"
    assert next(m for m in at.metric if m.label == "Waiting for a decision").value == "1"


def test_approving_applies_the_members_proposal_and_is_audited_with_the_colleague_name():
    reset_services()
    case = raise_case()
    at = AppTest.from_string(COLLEAGUE_PAGE, default_timeout=60).run()
    at.text_input(key=f"note-{case['case_id']}").set_value("Guardian confirmed.").run()
    at.button(key=f"approve-{case['case_id']}").click().run()
    assert not at.exception, [e.value for e in at.exception]
    from ai_chat_2026_12.ui.pension_state import get_logs

    c = get_logs()["cases"].get(case["case_id"])
    assert (
        c["status"] == "approved" and c["decided_by"] == "Drew Reviewer" and c["decision_note"] == "Guardian confirmed."
    )
    assert names() == {"Sam Morgan": 90, "Kit Morgan": 10}, "the proposed list must now be the member's beneficiaries"
    actions = get_logs()["audit"].actions()
    assert "nomination_updated" in actions and "case_approved" in actions
    assert next(m for m in at.metric if m.label == "Waiting for a decision").value == "0"


def test_rejecting_changes_nothing():
    reset_services()
    case = raise_case()
    at = AppTest.from_string(COLLEAGUE_PAGE, default_timeout=60).run()
    at.button(key=f"reject-{case['case_id']}").click().run()
    from ai_chat_2026_12.ui.pension_state import get_logs

    assert get_logs()["cases"].get(case["case_id"])["status"] == "rejected"
    assert names() == {"Sam Morgan": 100}


def test_approval_is_refused_if_the_members_nominations_changed_meanwhile():
    reset_services()
    case = raise_case()
    other = [{"name": "Taylor Morgan", "relationship": "spouse", "date_of_birth": "1986-03-03", "share_percent": 100}]
    httpx.post(
        "http://127.0.0.1:8001/internal/apply-reviewed-nominations",
        json={"member_id": "M-001", "nominations": other, "expected_before": BEFORE, "reviewer": "Quinn Reviewer"},
    )
    at = AppTest.from_string(COLLEAGUE_PAGE, default_timeout=60).run()
    at.button(key=f"approve-{case['case_id']}").click().run()
    from ai_chat_2026_12.ui.pension_state import get_logs

    assert get_logs()["cases"].get(case["case_id"])["status"] == "open", "a conflicting case must stay undecided"
    assert any("changed" in e.value for e in at.error)
    assert names() == {"Taylor Morgan": 100}


def test_other_case_types_are_marked_resolved_not_applied():
    reset_services()
    case = raise_case("escalation", payload=False, member=("M-002", "Riley Chen"))
    at = AppTest.from_string(COLLEAGUE_PAGE, default_timeout=60).run()
    assert not [b for b in at.button if b.key and b.key.startswith("approve-")], "nothing to apply for this type"
    at.button(key=f"resolve-{case['case_id']}").click().run()
    from ai_chat_2026_12.ui.pension_state import get_logs

    assert get_logs()["cases"].get(case["case_id"])["status"] == "resolved"


def test_the_case_queue_is_shared_between_browser_sessions():
    reset_services()
    case = raise_case()
    first = AppTest.from_string(COLLEAGUE_PAGE, default_timeout=60).run()
    second = AppTest.from_string(COLLEAGUE_PAGE, default_timeout=60).run()  # a different browser session
    for at in (first, second):
        assert next(m for m in at.metric if m.label == "Waiting for a decision").value == "1"
        assert any(case["case_id"] in e.label for e in at.expander)


def test_the_member_sees_the_status_but_has_no_way_to_decide():
    reset_services()
    case = raise_case()
    from ai_chat_2026_12.ui.pension_state import get_logs

    get_logs()["cases"].decide(case["case_id"], "approved", "Drew Reviewer", "Guardian confirmed.")
    at = AppTest.from_string(
        "from ai_chat_2026_12.ui import pension_page\npension_page.render()", default_timeout=60
    ).run()
    assert not at.exception, [e.value for e in at.exception]
    text = " ".join(m.value for m in at.markdown) + " ".join(c.value for c in at.caption)
    assert "Approved and done" in text and "Guardian confirmed." in text and "Drew Reviewer" in text
    assert not [b for b in at.button if b.label in {"Approve and apply", "Acknowledge", "Reject"}]


def test_switching_member_keeps_each_members_conversation():
    reset_services()
    at = AppTest.from_string(
        "from tests.pension_fakes import FakeAgent\n"
        "from ai_chat_2026_12.ui import pension_page\n"
        "pension_page.build_assistant = lambda ctx: FakeAgent([('end', 'Hello from ' + ctx.member_id)] * 5)\n"
        "pension_page.render()",
        default_timeout=60,
    ).run()
    at.chat_input[0].set_value("hi").run()
    alex_agent = agent_of(at)
    assert at.session_state["pension_messages"][-1]["content"] == "Hello from M-001"
    at.selectbox[0].set_value("M-002").run()
    assert at.session_state["pension_messages"] == [], "a different member starts a fresh chat"
    at.selectbox[0].set_value("M-001").run()
    assert agent_of(at) is alex_agent, "switching back must resume Alex's assistant, with its memory"
    assert at.session_state["pension_messages"][-1]["content"] == "Hello from M-001"


def test_refreshing_the_browser_resumes_the_conversation_and_the_pending_confirmation():
    """A refresh is a brand-new browser session: the conversation, the assistant's memory and any confirmation card
    waiting for the member must come back."""
    reset_services()
    script = (
        "from tests.pension_fakes import FakeAgent\n"
        "from tests.test_pension_ui import PAYMENT_REASON\n"
        "from ai_chat_2026_12.ui import pension_page\n"
        "pension_page.build_assistant = lambda ctx: FakeAgent([('interrupt', 'confirm_payment', PAYMENT_REASON), ('end', 'Done.')])\n"
        "pension_page.render()"
    )
    before = AppTest.from_string(script, default_timeout=60).run()
    before.chat_input[0].set_value("Please pay in 3000.").run()
    assert "Confirm your payment" in headings(before)
    agent = agent_of(before)

    after = AppTest.from_string(script, default_timeout=60).run()  # the refresh
    assert not after.exception, [e.value for e in after.exception]
    assert agent_of(after) is agent, "the same assistant, with its memory"
    assert [m["content"] for m in after.session_state["pension_messages"]] == ["Please pay in 3000."]
    assert "Confirm your payment" in headings(after), "the confirmation card is still waiting"
    after.button(key="card-i-1-confirm").click().run()
    assert agent.calls[-1][0]["interruptResponse"]["response"] == {"decision": "confirm"}


def test_a_refresh_returns_to_the_member_you_were_using():
    reset_services()
    script = (
        "from tests.pension_fakes import FakeAgent\n"
        "from ai_chat_2026_12.ui import pension_page\n"
        "pension_page.build_assistant = lambda ctx: FakeAgent([('end', 'ok')] * 3)\n"
        "pension_page.render()"
    )
    first = AppTest.from_string(script, default_timeout=60).run()
    first.selectbox[0].set_value("M-002").run()
    refreshed = AppTest.from_string(script, default_timeout=60).run()
    assert refreshed.selectbox[0].value == "M-002"
    assert refreshed.session_state["pension_ctx"].member_id == "M-002"


def test_demo_prompts_are_complete_and_cover_the_straightforward_and_the_edge_nomination():
    from ai_chat_2026_12.pension.mock_data import DEMO_MEMBER_IDS
    from ai_chat_2026_12.ui.pension_page import DEMO_PROMPTS

    assert set(DEMO_PROMPTS) <= set(DEMO_MEMBER_IDS)
    for member_id, prompts in DEMO_PROMPTS.items():
        for item in prompts:
            assert len(item) == 3 and all(isinstance(x, str) and x.strip() for x in item), (member_id, item)
    labels = {label: (text, expect) for label, text, expect in DEMO_PROMPTS["M-001"]}
    simple_text, _ = labels["Add a beneficiary: straightforward"]
    edge_text, edge_expect = labels["Add a beneficiary: edge case, needs a colleague"]
    assert "Taylor Morgan" in simple_text and "50%" in simple_text
    assert "Milagro" in edge_text and "14 March 2014" in edge_text and "95%" in edge_text
    assert "Acknowledge" in edge_expect and "Approve" in edge_expect


def test_the_demo_prompts_panel_shows_what_to_expect():
    reset_services()
    at = AppTest.from_string(
        "from ai_chat_2026_12.ui import pension_page\npension_page.render()", default_timeout=60
    ).run()
    assert not at.exception, [e.value for e in at.exception]
    captions = " ".join(c.value for c in at.caption)
    assert "What to expect:" in captions and "ONE case" in captions
    assert any("Milagro" in c.value for c in at.code)


# ---- failures: say what happened, log it, and recover --------------------------------------------------------------
class _Boom:
    """An assistant whose next call fails the way a hung connection does."""

    def __init__(self, error):
        self.error = error
        self.calls = []

    def __call__(self, agent_input):
        """Fail the way a hung connection does."""
        self.calls.append(agent_input)
        raise self.error


def test_a_timeout_is_explained_logged_and_the_assistant_recovers():
    import tests.pension_fakes as fakes

    fakes.BUILT.clear()  # AppTest re-runs the script on every interaction, so the count lives in this module
    reset_services()
    at = AppTest.from_string(
        "import httpx, openai\n"
        "import tests.pension_fakes as fakes\n"
        "from tests.pension_fakes import FakeAgent\n"
        "from tests.test_pension_ui import _Boom\n"
        "from ai_chat_2026_12.ui import pension_page\n"
        "def build(ctx, history=None):\n"
        "    fakes.BUILT.append(1)\n"
        "    if len(fakes.BUILT) == 1:\n"
        "        return _Boom(openai.APITimeoutError(request=httpx.Request('POST', 'http://x')))\n"
        "    return FakeAgent([('end', 'Back again.')] * 3)\n"
        "pension_page.build_assistant = build\n"
        "pension_page.render()",
        default_timeout=60,
    ).run()
    broken = agent_of(at)
    at.chat_input[0].set_value("pay in 500").run()
    assert not at.exception, [e.value for e in at.exception]
    reply = at.session_state["pension_messages"][-1]["content"]
    assert "did not answer in time" in reply and "send your request again" in reply and "APITimeoutError" in reply
    assert agent_of(at) is not broken, "a failed assistant must be replaced, or every later request would fail too"
    at.chat_input[0].set_value("pay in 500").run()
    assert at.session_state["pension_messages"][-1]["content"] == "Back again."


def test_the_model_clients_have_a_generous_connect_timeout_and_retries():
    """Regression: the OpenAI client's default 5 second connect timeout caused 'Request timed out.' on a slow network."""
    import httpx

    from ai_chat_2026_12.config import get_settings
    from ai_chat_2026_12.pension.models import build_model

    options = get_settings().http_options()
    assert isinstance(options["timeout"], httpx.Timeout) and options["timeout"].connect >= 30
    assert options["timeout"].read >= 60 and options["max_retries"] >= 3
    args = build_model().client_args
    assert args["timeout"].connect >= 30 and args["max_retries"] >= 3


def test_the_dashboard_says_the_yearly_figure_includes_the_scheme_addition():
    reset_services()
    at = AppTest.from_string(
        "from ai_chat_2026_12.ui import pension_page\npension_page.render()", default_timeout=60
    ).run()
    assert not at.exception, [e.value for e in at.exception]
    tile = next(m for m in at.metric if m.label == "Added this year")
    assert "PLUS the amount the scheme adds" in tile.help
    assert any("plus the scheme's addition" in p.text for p in at.progress)


def test_a_pending_confirmation_never_appears_as_text_in_the_chat():
    """Regression: the confirmation's raw data (ids, 'reason', 'name') leaked into the chat as a reply."""
    at = start(make_app("confirm_payment"))
    shown = " ".join(m.value for m in at.chat_message[-1].markdown) if at.chat_message else ""
    everything = " ".join(m.value for m in at.markdown) + shown
    assert (
        "before_tool_call" not in everything and "'reason'" not in everything and "interrupt" not in everything.lower()
    )
    assert "Confirm your payment" in headings(at), "the member still sees the card"


def test_a_failed_reset_says_so_and_does_not_pretend_it_worked():
    script = """
import httpx
from types import SimpleNamespace
from ai_chat_2026_12.ui import pension_page

def down(*args, **kwargs):
    raise httpx.ConnectError("refused")

pension_page.httpx = SimpleNamespace(get=httpx.get, post=down, HTTPError=httpx.HTTPError)
pension_page.render()
"""
    at = AppTest.from_string(script, default_timeout=60).run()
    next(b for b in at.sidebar.button if "Reset" in b.label).click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("Could not reset" in e.value for e in at.sidebar.error), [e.value for e in at.sidebar.error]
