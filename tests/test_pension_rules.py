"""Tests for pension/rules.py: contribution limits and the 25% top-up, beneficiary rules, and the risk scoring with
its boundaries. These pin the exact numbers the demo relies on.
"""

from datetime import date

import pytest

from ai_chat_2026_12.pension import rules

TODAY = date(2026, 12, 15)


# ---- contributions (BR-1 to BR-3, BR-9) -----------------------------------------------------------------------------
def test_alex_three_thousand_matches_the_requirements():
    r = rules.calculate_contribution(3000, 5000)
    assert r["valid"] and r["net"] == 3000.00 and r["relief"] == 750.00 and r["gross"] == 3750.00
    assert r["annual_total_after"] == 8750.00 and r["rule_failed"] is None


@pytest.mark.parametrize(
    ("net", "valid", "rule"),
    [(99.99, False, "BR-1"), (100, True, None), (10000, True, None), (10000.01, False, "BR-1")],
)
def test_payment_bounds(net, valid, rule):
    r = rules.calculate_contribution(net, 0)
    assert r["valid"] is valid and r["rule_failed"] == rule


def test_annual_limit_declines_dana_and_offers_the_maximum():
    r = rules.calculate_contribution(2000, 38000)
    assert not r["valid"] and r["rule_failed"] == "BR-3"
    assert r["annual_total_after"] == 40500.00
    assert r["max_payable_net"] == 1600.00


def test_exactly_reaching_the_annual_limit_is_allowed():
    r = rules.calculate_contribution(1600, 38000)
    assert r["valid"] and r["annual_total_after"] == 40000.00


def test_no_headroom_means_nothing_payable():
    assert rules.calculate_contribution(500, 40000)["max_payable_net"] == 0.0


def test_relief_rounds_to_pence():
    r = rules.calculate_contribution(100.01, 0)  # 25.0025 -> 25.00
    assert r["relief"] == 25.00 and r["gross"] == 125.01


# ---- nominations (BR-10 to BR-12) -----------------------------------------------------------------------------------
def nominee(name="Taylor Morgan", rel="spouse", dob="1986-03-03", share=60):
    """A beneficiary record for a test (defaults to Taylor Morgan, spouse, 60%)."""
    return {"name": name, "relationship": rel, "date_of_birth": dob, "share_percent": share}


def test_valid_split():
    r = rules.validate_nomination([nominee(), nominee("Sam Morgan", "sibling", "1988-07-21", 40)], TODAY)
    assert r == {"valid": True, "errors": [], "needs_review": False}


def test_shares_must_total_100():
    r = rules.validate_nomination([nominee(share=50), nominee("Sam Morgan", "sibling", "1988-07-21", 40)], TODAY)
    assert not r["valid"] and "100%" in r["errors"][0]


def test_between_one_and_five_beneficiaries():
    assert not rules.validate_nomination([], TODAY)["valid"]
    six = [nominee(f"P{i}", "other", "1980-01-01", share=100 if i == 0 else 1) for i in range(6)]
    assert not rules.validate_nomination(six, TODAY)["valid"]


def test_duplicates_missing_and_bad_fields():
    dup = rules.validate_nomination([nominee(share=50), nominee(share=50)], TODAY)
    assert any("more than once" in e for e in dup["errors"])
    missing = rules.validate_nomination([nominee(dob=None, share=100)], TODAY)
    assert any("date of birth" in e for e in missing["errors"])
    bad_rel = rules.validate_nomination([nominee(rel="neighbour", share=100)], TODAY)
    assert any("relationship" in e for e in bad_rel["errors"])
    frac = rules.validate_nomination([nominee(share=99.5)], TODAY)
    assert any("whole percentage" in e for e in frac["errors"])


def test_minor_needs_review_and_is_not_an_error():
    r = rules.validate_nomination([nominee("Kit Morgan", "child", "2014-12-16", 100)], TODAY)
    assert r["valid"] and r["needs_review"]  # 11 years old
    adult = rules.validate_nomination([nominee("Kit Morgan", "child", "2008-12-15", 100)], TODAY)
    assert adult["valid"] and not adult["needs_review"]  # turns 18 today


def test_replaces_all_beneficiaries():
    current = [{"name": "Sam Morgan"}]
    assert rules.replaces_all_beneficiaries(current, [{"name": "Taylor Morgan"}])
    assert not rules.replaces_all_beneficiaries(current, [{"name": "sam morgan"}, {"name": "Taylor Morgan"}])
    assert not rules.replaces_all_beneficiaries([], [{"name": "Taylor Morgan"}])


# ---- verification scoring (section 4.3) -----------------------------------------------------------------------------
def test_alex_is_low():
    r = rules.score_change_risk(None, 425, 3000, False)
    assert (r["score"], r["level"], r["action"], r["factors"]) == (0, "low", "proceed", [])


def test_riley_is_high_and_escalated():
    r = rules.score_change_risk(5, 3, 8000, True)
    assert (r["score"], r["level"], r["action"]) == (100, "high", "escalate")
    assert r["factors"] == [
        rules.FACTOR_RECENT_DETAILS,
        rules.FACTOR_NEW_ACCOUNT,
        rules.FACTOR_LARGE_PAYMENT,
        rules.FACTOR_REPLACES_ALL,
    ]


def test_jamie_is_medium_and_flagged():
    r = rules.score_change_risk(None, 4, 500, False)
    assert (r["score"], r["level"], r["action"]) == (30, "medium", "flag")


def test_level_boundaries():
    assert rules.score_change_risk(None, 4, 100, False)["level"] == "medium"  # 30
    assert rules.score_change_risk(5, None, 100, False)["level"] == "medium"  # 35
    assert rules.score_change_risk(5, 3, 100, False)["score"] == 65  # high from 60
    assert rules.score_change_risk(5, 3, 100, False)["level"] == "high"
    assert rules.score_change_risk(None, None, 5000, False)["score"] == 0  # 5000 is not above 5000
    assert rules.score_change_risk(None, None, 5000.01, False)["score"] == 15
    assert rules.score_change_risk(14, None, 100, False)["score"] == 0  # 14 days is not "last 14 days"
    assert rules.score_change_risk(13, None, 100, False)["score"] == 35


def test_vulnerability_always_escalates_even_with_zero_score():
    r = rules.score_change_risk(None, None, 100, False, vulnerability_flag=True)
    assert r["score"] == 0 and r["level"] == "low" and r["vulnerability"] and r["action"] == "escalate"
