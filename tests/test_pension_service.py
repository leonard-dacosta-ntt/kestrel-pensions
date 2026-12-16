"""Tests for the pension service logic: overview, beneficiary updates, crediting a payment once, and a colleague's
approved change (including the conflict check).
"""

from datetime import date

from ai_chat_2026_12.services.pension_mcp.service import PensionService

TODAY = date(2026, 12, 15)


def taylor(share=60):
    """A beneficiary: Taylor Morgan, spouse."""
    return {"name": "Taylor Morgan", "relationship": "spouse", "date_of_birth": "1986-03-03", "share_percent": share}


def sam(share=40):
    """A beneficiary: Sam Morgan, sibling."""
    return {"name": "Sam Morgan", "relationship": "sibling", "date_of_birth": "1988-07-21", "share_percent": share}


def test_overview_matches_the_requirements_for_alex():
    o = PensionService().get_overview("M-001")
    assert o["name"] == "Alex Morgan" and o["pot_value"] == 48250.00
    assert o["gross_contributions_this_tax_year"] == 5000.00 and o["details_changed_days_ago"] is None
    assert o["newest_account_linked_days_ago"] == 270 and not o["vulnerability_flag"]
    assert {a["account_id"] for a in o["linked_accounts"]} == {"A-4821", "A-9915"}


def test_unknown_member():
    assert PensionService().get_overview("M-999")["error"] == "MEMBER_NOT_FOUND"
    assert PensionService().update_nominations("M-999", [sam(100)])["error"] == "MEMBER_NOT_FOUND"


def test_valid_nomination_update_replaces_the_list():
    s = PensionService()
    r = s.update_nominations("M-001", [taylor(), sam()], TODAY)
    assert r["status"] == "updated"
    assert [n["name"] for n in s.get_nominations("M-001")["nominations"]] == ["Taylor Morgan", "Sam Morgan"]


def test_invalid_update_is_rejected_and_changes_nothing():
    s = PensionService()
    r = s.update_nominations("M-001", [taylor(50), sam(40)], TODAY)
    assert r["status"] == "rejected" and "100%" in r["errors"][0]
    assert [n["name"] for n in s.get_nominations("M-001")["nominations"]] == ["Sam Morgan"]


def test_minor_beneficiary_needs_review_and_is_not_applied():
    s = PensionService()
    kid = {"name": "Kit Morgan", "relationship": "child", "date_of_birth": "2014-12-16", "share_percent": 100}
    assert s.update_nominations("M-001", [kid], TODAY)["status"] == "needs_review"
    assert [n["name"] for n in s.get_nominations("M-001")["nominations"]] == ["Sam Morgan"]


def test_completed_payment_credits_once():
    s = PensionService()
    r1 = s.contribution_completed("P-1", "M-001", 3000, 750, 3750)
    r2 = s.contribution_completed("P-1", "M-001", 3000, 750, 3750)  # notification delivered twice
    assert r1["status"] == "recorded" and r2["status"] == "already_recorded"
    o = s.get_overview("M-001")
    assert o["pot_value"] == 48250.00 + 3750.00
    assert o["gross_contributions_this_tax_year"] == 5000.00 + 3750.00


def test_reset_restores_the_demo_data():
    s = PensionService()
    s.contribution_completed("P-1", "M-001", 3000, 750, 3750)
    s.update_nominations("M-001", [taylor(100)], TODAY)
    s.reset()
    assert s.get_overview("M-001")["pot_value"] == 48250.00
    assert s.get_nominations("M-001")["nominations"][0]["name"] == "Sam Morgan"


def test_allowance_reports_gross_ytd():
    assert PensionService().allowance("M-004")["gross_ytd"] == 38000.00


# ---- colleague-approved nominations (not an agent tool) ---------------------------------------------------------------
KIT = {"name": "Kit Morgan", "relationship": "child", "date_of_birth": "2014-03-14", "share_percent": 10}


def reviewed(service, proposal, before=None, reviewer="Drew Reviewer"):
    """Apply a colleague-approved nomination list, by default against the member's current list."""
    before = before if before is not None else service.get_nominations("M-001")["nominations"]
    return service.apply_reviewed_nominations("M-001", proposal, before, reviewer, TODAY)


def test_a_reviewer_can_apply_a_list_that_includes_a_minor():
    s = PensionService()
    r = reviewed(s, [sam(90), KIT])
    assert r["status"] == "updated" and r["reviewed_by"] == "Drew Reviewer"
    assert {n["name"]: n["share_percent"] for n in s.get_nominations("M-001")["nominations"]} == {
        "Sam Morgan": 90,
        "Kit Morgan": 10,
    }


def test_the_agent_facing_update_still_refuses_the_same_minor_list():
    s = PensionService()
    assert s.update_nominations("M-001", [sam(90), KIT], TODAY)["status"] == "needs_review"


def test_a_reviewed_change_is_refused_if_nominations_changed_since_the_request():
    s = PensionService()
    stale = s.get_nominations("M-001")["nominations"]
    s.update_nominations("M-001", [taylor(100)], TODAY)
    r = reviewed(s, [sam(90), KIT], before=stale)
    assert r["status"] == "conflict" and r["current"][0]["name"] == "Taylor Morgan"


def test_a_reviewed_change_still_has_to_be_valid_and_name_a_reviewer():
    s = PensionService()
    assert reviewed(s, [sam(50), KIT])["status"] == "rejected"
    assert reviewed(s, [sam(90), KIT], reviewer="  ")["status"] == "rejected"
    assert s.apply_reviewed_nominations("M-999", [sam(100)], [], "Drew Reviewer", TODAY)["error"] == "MEMBER_NOT_FOUND"
    assert [n["name"] for n in s.get_nominations("M-001")["nominations"]] == ["Sam Morgan"]
