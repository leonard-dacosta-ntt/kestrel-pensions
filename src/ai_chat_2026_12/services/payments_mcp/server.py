"""Payments service as an MCP server plus a bank SIMULATION (not agent tools).

Run:  python -m ai_chat_2026_12.services.payments_mcp.server
"""

from __future__ import annotations

import logging
import os
from typing import Any

import httpx
from mcp.server.mcpserver import MCPServer
from starlette.requests import Request
from starlette.responses import JSONResponse

from ai_chat_2026_12.services.payments_mcp.service import PaymentService

HOST = "127.0.0.1"
PORT = int(os.environ.get("PAYMENTS_MCP_PORT", "8002"))
PENSION_URL = os.environ.get("PENSION_INTERNAL_URL", "http://127.0.0.1:8001")


def _allowance_lookup(member_id: str) -> float:
    """Ask the pension service how much this member has already paid in this tax year (gross), so the payments
    service can enforce the yearly limit itself.
    """
    r = httpx.get(f"{PENSION_URL}/internal/allowance/{member_id}", timeout=5)
    r.raise_for_status()
    return float(r.json()["gross_ytd"])


def _notify(payload: dict[str, Any]) -> None:
    """Tell the pension service that a payment completed so it can credit the pot. A stand-in for the webhook a real
    payment provider would send.
    """
    httpx.post(f"{PENSION_URL}/internal/contribution-completed", json=payload, timeout=5).raise_for_status()


async def _json_object(request: Request) -> dict[str, Any] | None:
    """The request body as a JSON object, or None when it is not one (so the route can answer 400, not crash)."""
    try:
        body = await request.json()
    except ValueError:
        return None
    return body if isinstance(body, dict) else None


def _bad_request(message: str) -> JSONResponse:
    """A clear 400 for a malformed request. The caller gets a reason it can log."""
    return JSONResponse({"error": "BAD_REQUEST", "message": message}, status_code=400)


def build_server(service: PaymentService | None = None) -> MCPServer:
    """Create the payments MCP server.

    Two AGENT TOOLS (create_payment, get_payment_status) plus routes the assistant cannot call: the bank simulation,
    reset and health. Keeping the bank routes out of the tool list is what stops the assistant authorising a payment.
    """
    service = service or PaymentService(allowance_lookup=_allowance_lookup, notify=_notify)
    server = MCPServer("payments-service")

    @server.tool(
        description=(
            "Create a one-off pension payment of the given NET amount (GBP, between 100 and 10,000) from one of the "
            "member's linked accounts. This starts a payment that the MEMBER must then authorise at their bank: no "
            "money moves until they do. It needs the member's confirmation first. Returns a payment_id and a "
            "bank_session. member_id: always pass 'ME'. request_key: always pass 'AUTO' (the application sets it)."
        )
    )
    def create_payment(member_id: str, source_account_id: str, amount: float, request_key: str) -> dict[str, Any]:
        """MCP tool: start a payment. The member must then authorise it at their bank. (The text the model sees is the
        `description` on the decorator above.)
        """
        return service.create_payment(member_id, source_account_id, amount, request_key)

    @server.tool(
        description=(
            "Get the status of a payment: awaiting_authorisation, completed, or failed (with a reason: declined, "
            "abandoned or expired). Call it after the member says they have finished at their bank. Only a status of "
            "'completed' means money moved."
        )
    )
    def get_payment_status(payment_id: str) -> dict[str, Any]:
        """MCP tool: awaiting_authorisation, completed, or failed with a reason."""
        return service.get_payment_status(payment_id)

    # --- bank simulation and admin routes: NOT agent tools ------------------------------------------------------
    @server.custom_route("/bank/{bank_session}", methods=["GET"])
    async def bank_info(request: Request) -> JSONResponse:
        """Route, NOT a tool: the details the mock bank page shows (payee, amount, source account)."""
        return JSONResponse(service.bank_info(request.path_params["bank_session"]))

    @server.custom_route("/bank/{bank_session}/decision", methods=["POST"])
    async def bank_decision(request: Request) -> JSONResponse:
        """Route, NOT a tool: the member's decision at the mock bank (authorise, decline or abandon). The only way a
        payment can complete or fail.
        """
        body = await _json_object(request)
        if body is None:
            return _bad_request('The body must be a JSON object such as {"decision": "authorise"}.')
        return JSONResponse(service.bank_decision(request.path_params["bank_session"], str(body.get("decision", ""))))

    @server.custom_route("/internal/reset", methods=["POST"])
    async def reset(request: Request) -> JSONResponse:
        """Route, NOT a tool: restore the demo data (the Reset demo data button)."""
        service.reset()
        return JSONResponse({"status": "reset"})

    @server.custom_route("/health", methods=["GET"])
    async def health(request: Request) -> JSONResponse:
        """Route: lets the status dots and the run script check that this service is up."""
        return JSONResponse({"status": "ok", "service": "payments"})

    return server


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    build_server().run(transport="streamable-http", host=HOST, port=PORT)
