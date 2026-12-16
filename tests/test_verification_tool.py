"""Tests for the verification agent: its scoring tool and its public agent card."""

import json

from ai_chat_2026_12.services.verification_a2a.server import assess_change_risk


def test_tool_function_returns_the_deterministic_json():
    riley = json.loads(assess_change_risk(5, 3, 8000, True, False))
    assert riley["score"] == 100 and riley["level"] == "high" and riley["action"] == "escalate"
    alex = json.loads(assess_change_risk(None, 425, 3000, False, False))
    assert alex == {"score": 0, "level": "low", "factors": [], "vulnerability": False, "action": "proceed"}
    casey = json.loads(assess_change_risk(None, 730, 0, False, True))
    assert casey["action"] == "escalate" and casey["vulnerability"] is True


# ---- the agent card (the public description of this agent for other agents) -----------------------------------------
def test_the_agent_card_is_explicit_and_matches_the_requirements():
    from ai_chat_2026_12.services.verification_a2a.server import CARD_VERSION, SKILL_ID, build_server

    card = build_server().public_agent_card
    assert card.name == "Change Verification Agent"
    assert card.version == CARD_VERSION and CARD_VERSION != "0.0.1", "a real version, not the library default"
    assert [s.id for s in card.skills] == [SKILL_ID] == ["assess_change_risk"]
    skill = card.skills[0]
    assert skill.name == "Assess change risk" and "proceed, flag or escalate" in skill.description
    assert {"risk", "fraud", "vulnerability"} <= set(skill.tags)
    assert skill.examples and "net_amount" in skill.examples[0]
    assert skill.input_modes == ["text"] and skill.output_modes == ["text"]


def test_the_card_does_not_leak_the_internal_tool_name():
    from ai_chat_2026_12.services.verification_a2a.server import build_server

    skills = build_server().public_agent_card.skills
    assert "score_change_risk" not in {s.id for s in skills} | {s.name for s in skills}
