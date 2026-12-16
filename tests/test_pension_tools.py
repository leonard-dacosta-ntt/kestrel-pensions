"""Tests for the assistant's local tools: the calculations, building the verification request from real data, a
refused or unusable verification never allowing a change, and the case rules.
"""

import asyncio
import json

import pytest

from ai_chat_2026_12.pension.tools import make_local_tools, parse_verification
from ai_chat_2026_12.services.verification_a2a.server import assess_change_risk
from tests.pension_fakes import make_ctx


def tools_for(member_id="M-001", verifier=None):
    """The local tools for a member, with a verifier that runs the real scoring rules and no model."""
    ctx, *_ = make_ctx(member_id)
    sent = []

    async def default_verifier(text: str) -> str:
        """A verifier that uses the real scoring rules directly (what the verification agent does, minus the model)."""
        sent.append(text)
        facts = json.loads(text.split("Facts: ", 1)[1])
        return assess_change_risk(**facts)  # the real deterministic scoring, no model

    ctx.verifier = verifier or default_verifier
    named = {t.tool_name: t for t in make_local_tools(ctx)}
    return ctx, named, sent


def call(tool, **kwargs):
    """Call a tool and parse its JSON reply."""
    result = tool(**kwargs)
    if asyncio.iscoroutine(result):
        result = asyncio.run(result)
    return json.loads(result)


def test_calculate_contribution_uses_the_members_real_year_to_date():
    _, t, _ = tools_for()
    r = call(t["calculate_contribution"], net_amount=3000)
    assert (r["valid"], r["gross"], r["annual_total_after"]) == (True, 3750.0, 8750.0)
    dana = call(tools_for("M-004")[1]["calculate_contribution"], net_amount=2000)
    assert not dana["valid"] and dana["max_payable_net"] == 1600.0


def test_validate_nomination_tool():
    _, t, _ = tools_for()
    bad = [{"name": "A", "relationship": "spouse", "date_of_birth": "1990-01-01", "share_percent": 90}]
    assert not call(t["validate_nomination"], nominations=bad)["valid"]


def test_assess_risk_builds_facts_from_the_service_not_from_the_model():
    ctx, t, sent = tools_for("M-002")
    proposed = [{"name": "Mika Chen", "relationship": "other", "date_of_birth": "1990-01-01", "share_percent": 100}]
    r = call(t["assess_risk"], net_amount=8000, proposed_nominations=proposed)
    facts = json.loads(sent[0].split("Facts: ", 1)[1])
    assert facts == {
        "details_changed_days_ago": 5,
        "newest_account_linked_days_ago": 3,
        "net_amount": 8000,
        "replaces_all_beneficiaries": True,
        "vulnerability_flag": False,
    }
    assert (r["score"], r["level"], r["action"]) == (100, "high", "escalate")
    assert ctx.verification["action"] == "escalate" and ctx.verification["replaces_all"] is True


def test_assess_risk_for_alex_is_low_and_nomination_only_ignores_the_account_age():
    ctx, t, sent = tools_for("M-001")
    keep_sam = [{"name": "Sam Morgan", "relationship": "sibling", "date_of_birth": "1988-07-21", "share_percent": 100}]
    r = call(t["assess_risk"], net_amount=0, proposed_nominations=keep_sam)
    assert r["action"] == "proceed" and ctx.verification["replaces_all"] is False
    assert json.loads(sent[0].split("Facts: ", 1)[1])["newest_account_linked_days_ago"] is None


def test_vulnerable_member_is_escalated_even_with_a_zero_score():
    ctx, t, _ = tools_for("M-003")
    r = call(t["assess_risk"], net_amount=100)
    assert r["score"] == 0 and r["vulnerability"] is True and r["action"] == "escalate"


@pytest.mark.parametrize(
    "reply",
    [
        "not json at all",
        '{"score": 1}',
        '{"score":1,"level":"low","factors":[],"vulnerability":false,"action":"maybe"}',
    ],
)
def test_unusable_verification_replies_never_allow_proceeding(reply):
    async def bad(_):
        """A verifier that returns the given unusable reply."""
        return reply

    ctx, t, _ = tools_for(verifier=bad)
    r = call(t["assess_risk"], net_amount=100)
    assert r["error"] == "VERIFICATION_UNAVAILABLE" and ctx.verification is None


def test_unreachable_verifier_never_allows_proceeding():
    async def down(_):
        """A verifier that cannot be reached."""
        raise ConnectionError("agent down")

    ctx, t, _ = tools_for(verifier=down)
    assert call(t["assess_risk"], net_amount=100)["error"] == "VERIFICATION_UNAVAILABLE" and ctx.verification is None


def test_parse_verification_accepts_text_around_the_json():
    ok = 'Here you go: {"score":0,"level":"low","factors":[],"vulnerability":false,"action":"proceed"} thanks'
    assert parse_verification(ok)["action"] == "proceed"


def test_create_case_records_factors_and_audits():
    ctx, t, _ = tools_for("M-002")
    call(t["assess_risk"], net_amount=8000)
    r = call(t["create_case"], case_type="escalation", reason="high risk", summary="wants 8000")
    case = ctx.cases.cases()[0]
    assert r["case_id"] == case["case_id"] == "C-001" and case["member_name"] == "Riley Chen" and case["factors"]
    assert ctx.audit.actions() == ["escalated"]
    assert call(t["create_case"], case_type="nonsense", reason="x", summary="y")["error"] == "INVALID_CASE_TYPE"


def test_adviser_request_is_audited_as_a_handoff():
    ctx, t, _ = tools_for()
    call(t["create_case"], case_type="adviser_request", reason="asked for advice", summary="should I pay in more")
    assert ctx.audit.actions() == ["handoff"]


def test_search_rules_returns_cited_text():
    _, t, _ = tools_for()
    assert "[Page" in t["search_rules"]("limits")


# ---- cases: complete proposals only, status for the member ---------------------------------------------------------
KIT = {"name": "Kit Morgan", "relationship": "child", "date_of_birth": "2014-03-14", "share_percent": 10}
SAM90 = {"name": "Sam Morgan", "relationship": "sibling", "date_of_birth": "1988-07-21", "share_percent": 90}


def test_a_minor_case_needs_the_complete_proposal_and_is_not_created_early():
    ctx, t, _ = tools_for()
    incomplete = [
        {"name": "Kit Morgan", "date_of_birth": "2014-03-14", "share_percent": 5}
    ]  # no relationship, shares != 100
    r = call(
        t["create_case"],
        case_type="minor_beneficiary",
        reason="under 18",
        summary="add Kit",
        proposed_nominations=incomplete,
    )
    assert r["error"] == "INCOMPLETE_PROPOSAL" and ctx.cases.cases() == []
    r = call(t["create_case"], case_type="minor_beneficiary", reason="under 18", summary="add Kit")
    assert r["error"] == "INCOMPLETE_PROPOSAL" and ctx.cases.cases() == []


def test_a_minor_case_is_refused_when_nobody_is_under_18():
    ctx, t, _ = tools_for()
    adult = [{"name": "Sam Morgan", "relationship": "sibling", "date_of_birth": "1988-07-21", "share_percent": 100}]
    assert (
        call(t["create_case"], case_type="minor_beneficiary", reason="x", summary="y", proposed_nominations=adult)[
            "error"
        ]
        == "NOT_NEEDED"
    )
    assert ctx.cases.cases() == []


def test_a_complete_minor_proposal_creates_one_case_with_the_proposal_and_the_current_list():
    ctx, t, _ = tools_for()
    r = call(
        t["create_case"],
        case_type="minor_beneficiary",
        reason="under 18",
        summary="add Kit",
        proposed_nominations=[SAM90, KIT],
    )
    case = ctx.cases.get(r["case_id"])
    assert case["payload"]["proposed"] == [SAM90, KIT]
    assert [n["name"] for n in case["payload"]["before"]] == ["Sam Morgan"]
    again = call(
        t["create_case"],
        case_type="minor_beneficiary",
        reason="under 18",
        summary="add Kit",
        proposed_nominations=[SAM90, KIT],
    )
    assert ctx.cases.get(r["case_id"])["status"] == "superseded", "a repeat must not leave two open cases"
    assert ctx.cases.get(again["case_id"])["status"] == "open"


def test_list_my_requests_shows_status_and_notes_for_this_member_only():
    ctx, t, _ = tools_for()
    mine = call(
        t["create_case"], case_type="adviser_request", reason="asked for advice", summary="should I pay in more"
    )
    ctx.cases.add("escalation", "M-002", "Riley Chen", "risk", "other member")
    ctx.cases.decide(mine["case_id"], "resolved", "Drew Reviewer", "Adviser will call you.")
    rows = call(t["list_my_requests"])["requests"]
    assert [(r["case_id"], r["status"], r["decided_by"], r["decision_note"]) for r in rows] == [
        (mine["case_id"], "resolved", "Drew Reviewer", "Adviser will call you.")
    ]
