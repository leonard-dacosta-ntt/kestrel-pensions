"""Integration tests against the RUNNING services (scripts/run_demo.sh). Skipped automatically if they are down."""

import json

import httpx
import pytest
from strands.tools.mcp import MCPClient

PENSION, PAYMENTS = "http://127.0.0.1:8001", "http://127.0.0.1:8002"


def _up(url: str) -> bool:
    """True if the service at this address answers its health check."""
    try:
        return httpx.get(f"{url}/health", timeout=1).status_code == 200
    except httpx.HTTPError:
        return False


pytestmark = pytest.mark.skipif(not (_up(PENSION) and _up(PAYMENTS)), reason="demo services are not running")


def call(client: MCPClient, name: str, **args):
    """Call a tool on a running service and parse the JSON reply."""
    res = client.call_tool_sync("t", name, args)
    assert res["status"] == "success", res
    return json.loads(res["content"][0]["text"])


@pytest.fixture(autouse=True)
def fresh_state():
    """Before every test: restore the demo data."""
    httpx.post(f"{PENSION}/internal/reset")
    httpx.post(f"{PAYMENTS}/internal/reset")


@pytest.fixture
def clients():
    """Open MCP connections to both running services for one test."""
    pension, payments = MCPClient(url=f"{PENSION}/mcp"), MCPClient(url=f"{PAYMENTS}/mcp")
    with pension, payments:
        yield pension, payments


def test_services_expose_the_expected_tools_and_not_the_internal_ones(clients):
    pension, payments = clients
    assert {t.tool_name for t in pension.list_tools_sync()} == {
        "get_pension_overview",
        "get_nominations",
        "update_nominations",
    }
    assert {t.tool_name for t in payments.list_tools_sync()} == {"create_payment", "get_payment_status"}


def test_authorised_payment_credits_the_pension_exactly_once(clients):
    pension, payments = clients
    before = call(pension, "get_pension_overview", member_id="M-001")
    p = call(payments, "create_payment", member_id="M-001", source_account_id="A-4821", amount=3000, request_key="it-1")
    assert p["status"] == "awaiting_authorisation"
    assert call(pension, "get_pension_overview", member_id="M-001")["pot_value"] == before["pot_value"]  # nothing yet

    bank = httpx.post(f"{PAYMENTS}/bank/{p['bank_session']}/decision", json={"decision": "authorise"}).json()
    assert bank["status"] == "completed"
    assert call(payments, "get_payment_status", payment_id=p["payment_id"])["status"] == "completed"
    after = call(pension, "get_pension_overview", member_id="M-001")
    assert after["pot_value"] == before["pot_value"] + 3750.00
    assert after["gross_contributions_this_tax_year"] == 5000.00 + 3750.00


def test_abandoned_payment_credits_nothing_and_cannot_be_revived(clients):
    pension, payments = clients
    before = call(pension, "get_pension_overview", member_id="M-001")
    p = call(payments, "create_payment", member_id="M-001", source_account_id="A-4821", amount=2000, request_key="it-2")
    httpx.post(f"{PAYMENTS}/bank/{p['bank_session']}/decision", json={"decision": "abandon"})
    late = httpx.post(f"{PAYMENTS}/bank/{p['bank_session']}/decision", json={"decision": "authorise"}).json()
    assert late["error"] == "ALREADY_FINAL"
    assert call(payments, "get_payment_status", payment_id=p["payment_id"])["failure_reason"] == "abandoned"
    assert call(pension, "get_pension_overview", member_id="M-001")["pot_value"] == before["pot_value"]


def test_nomination_update_over_mcp(clients):
    pension, _ = clients
    new = [
        {"name": "Taylor Morgan", "relationship": "spouse", "date_of_birth": "1986-03-03", "share_percent": 60},
        {"name": "Sam Morgan", "relationship": "sibling", "date_of_birth": "1988-07-21", "share_percent": 40},
    ]
    assert call(pension, "update_nominations", member_id="M-001", nominations=new)["status"] == "updated"
    assert [n["name"] for n in call(pension, "get_nominations", member_id="M-001")["nominations"]] == [
        "Taylor Morgan",
        "Sam Morgan",
    ]
    bad = [dict(new[0], share_percent=50), new[1]]
    assert call(pension, "update_nominations", member_id="M-001", nominations=bad)["status"] == "rejected"
