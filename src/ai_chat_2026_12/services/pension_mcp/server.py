"""Pension service as an MCP server (streamable HTTP) plus two internal, non-agent routes.

Run:  python -m ai_chat_2026_12.services.pension_mcp.server
"""

from __future__ import annotations

import os
from typing import Any

from mcp.server.mcpserver import MCPServer
from starlette.requests import Request
from starlette.responses import JSONResponse

from ai_chat_2026_12.services.pension_mcp.service import PensionService

HOST = "127.0.0.1"
PORT = int(os.environ.get("PENSION_MCP_PORT", "8001"))

MEMBER_ID_HELP = "The member's ID. Always pass 'ME': the application fills in the signed-in member's real ID."


def build_server(service: PensionService | None = None) -> MCPServer:
    service = service or PensionService()
    server = MCPServer("pension-service")

    @server.tool(
        description=(
            "Get the member's pension overview: pot value, contributions paid in this tax year (gross) and the annual "
            "limit, linked bank accounts (with how long ago each was linked), recent details changes and any "
            "vulnerability flag. Call this ONCE before preparing a payment or a nomination change. " + MEMBER_ID_HELP
        )
    )
    def get_pension_overview(member_id: str) -> dict[str, Any]:
        return service.get_overview(member_id)

    @server.tool(
        description=(
            "Get the member's current nominated beneficiaries (name, relationship, date of birth, share percent). "
            "Call this once before proposing a nomination change. " + MEMBER_ID_HELP
        )
    )
    def get_nominations(member_id: str) -> dict[str, Any]:
        return service.get_nominations(member_id)

    @server.tool(
        description=(
            "Replace the member's complete list of beneficiaries. This changes who receives the pension, so it needs "
            "the member's confirmation and a passed verification check first. Send the FULL new list, not just the "
            "changes. Each item: name, relationship (spouse, civil partner, child, parent, sibling, other), "
            "date_of_birth (YYYY-MM-DD), share_percent (whole number; all shares must total 100). " + MEMBER_ID_HELP
        )
    )
    def update_nominations(member_id: str, nominations: list[dict[str, Any]]) -> dict[str, Any]:
        return service.update_nominations(member_id, nominations)

    # --- internal routes: NOT agent tools --------------------------------------------------------------------
    @server.custom_route("/internal/contribution-completed", methods=["POST"])
    async def contribution_completed(request: Request) -> JSONResponse:
        body = await request.json()
        result = service.contribution_completed(
            payment_id=str(body["payment_id"]),
            member_id=str(body["member_id"]),
            net=float(body["net"]),
            relief=float(body["relief"]),
            gross=float(body["gross"]),
        )
        return JSONResponse(result)

    @server.custom_route("/internal/allowance/{member_id}", methods=["GET"])
    async def allowance(request: Request) -> JSONResponse:
        return JSONResponse(service.allowance(request.path_params["member_id"]))

    @server.custom_route("/internal/nominations/{member_id}", methods=["GET"])
    async def nominations_for_review(request: Request) -> JSONResponse:
        return JSONResponse(service.get_nominations(request.path_params["member_id"]))

    @server.custom_route("/internal/apply-reviewed-nominations", methods=["POST"])
    async def apply_reviewed(request: Request) -> JSONResponse:
        body = await request.json()
        return JSONResponse(
            service.apply_reviewed_nominations(
                member_id=str(body["member_id"]),
                nominations=list(body["nominations"]),
                expected_before=list(body["expected_before"]),
                reviewer=str(body.get("reviewer", "")),
            )
        )

    @server.custom_route("/internal/reset", methods=["POST"])
    async def reset(request: Request) -> JSONResponse:
        service.reset()
        return JSONResponse({"status": "reset"})

    @server.custom_route("/health", methods=["GET"])
    async def health(request: Request) -> JSONResponse:
        return JSONResponse({"status": "ok", "service": "pension"})

    return server


if __name__ == "__main__":
    build_server().run(transport="streamable-http", host=HOST, port=PORT)
