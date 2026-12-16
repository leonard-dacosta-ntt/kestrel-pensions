"""Tests for the colleague case queue: a newer case replaces an older one, acknowledging keeps a case open, a decision
is final, and a member can never act on their own case.
"""

from ai_chat_2026_12.pension.audit import CaseQueue


def make(queue=None, **kwargs):
    """A queue with one case in it (or one more case in an existing queue)."""
    queue = queue or CaseQueue()
    args = {
        "case_type": "minor_beneficiary",
        "member_id": "M-001",
        "member_name": "Alex Morgan",
        "reason": "r",
        "summary": "s",
    }
    args.update(kwargs)
    return queue, queue.add(**args)


def test_a_new_case_supersedes_an_earlier_open_case_of_the_same_type_for_the_same_member():
    q, first = make()
    _, second = make(q)
    assert q.get(first["case_id"])["status"] == "superseded"
    assert q.get(second["case_id"])["status"] == "open"
    assert [c["case_id"] for c in q.for_member("M-001")] == [second["case_id"]]


def test_different_members_or_types_do_not_supersede_each_other():
    q, a = make()
    make(q, member_id="M-002", member_name="Riley Chen")
    make(q, case_type="escalation")
    assert q.get(a["case_id"])["status"] == "open"


def test_acknowledge_keeps_the_case_open_for_a_decision():
    q, c = make()
    assert q.acknowledge(c["case_id"], by="Drew Reviewer")
    got = q.get(c["case_id"])
    assert got["status"] == "acknowledged" and got["decided_by"] == "Drew Reviewer"
    assert q.decide(c["case_id"], "approved", "Quinn Reviewer", "ok")
    assert q.get(c["case_id"])["status"] == "approved"


def test_the_member_who_raised_a_case_can_never_acknowledge_or_decide_it():
    q, c = make()
    for who in ("Alex Morgan", "alex morgan", "M-001", "", None):
        assert not q.acknowledge(c["case_id"], by=who)
        assert not q.decide(c["case_id"], "approved", who or "", "me")
    assert q.get(c["case_id"])["status"] == "open"


def test_a_decided_case_cannot_be_decided_again():
    q, c = make()
    assert q.decide(c["case_id"], "rejected", "Drew Reviewer", "no")
    assert not q.decide(c["case_id"], "approved", "Quinn Reviewer", "changed my mind")
    assert q.get(c["case_id"])["status"] == "rejected"


def test_only_real_decisions_are_accepted():
    import pytest

    q, c = make()
    with pytest.raises(ValueError):
        q.decide(c["case_id"], "open", "Drew Reviewer")


def test_clear_empties_the_queue():
    q, _ = make()
    q.clear()
    assert q.cases() == []
