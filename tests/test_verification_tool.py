import json

from ai_chat_2026_12.services.verification_a2a.server import assess_change_risk


def test_tool_function_returns_the_deterministic_json():
    riley = json.loads(assess_change_risk(5, 3, 8000, True, False))
    assert riley["score"] == 100 and riley["level"] == "high" and riley["action"] == "escalate"
    alex = json.loads(assess_change_risk(None, 425, 3000, False, False))
    assert alex == {"score": 0, "level": "low", "factors": [], "vulnerability": False, "action": "proceed"}
    casey = json.loads(assess_change_risk(None, 730, 0, False, True))
    assert casey["action"] == "escalate" and casey["vulnerability"] is True
