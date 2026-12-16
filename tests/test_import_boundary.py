"""Architecture guarantees (FR-14, NFR-5): the processes talk only over MCP/A2A/HTTP, never through imports."""

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "ai_chat_2026_12"
SERVICES = ("pension_mcp", "payments_mcp", "verification_a2a")


def imports_of(path: Path) -> set[str]:
    """Every module named in an import statement in a file."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            found.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
    return found


def files(folder: str) -> list[Path]:
    """All Python files under a folder of the package."""
    return [p for p in (SRC / folder).rglob("*.py")]


def test_app_code_never_imports_service_code():
    offenders = {
        str(p.relative_to(SRC)): sorted(m for m in imports_of(p) if m.startswith("ai_chat_2026_12.services"))
        for folder in ("ui", "pension", "rag", "chat")
        for p in files(folder)
        if any(m.startswith("ai_chat_2026_12.services") for m in imports_of(p))
    }
    assert offenders == {}


def test_services_never_import_the_ui_or_each_other():
    offenders = {}
    for service in SERVICES:
        others = [s for s in SERVICES if s != service]
        for p in files(f"services/{service}"):
            bad = [
                m
                for m in imports_of(p)
                if m.startswith("ai_chat_2026_12.ui")
                or m.startswith("streamlit")
                or any(m.startswith(f"ai_chat_2026_12.services.{o}") for o in others)
            ]
            if bad:
                offenders[str(p.relative_to(SRC))] = bad
    assert offenders == {}


def test_only_the_bank_route_completes_payments_and_it_is_not_an_agent_tool():
    payments = (SRC / "services/payments_mcp/server.py").read_text()
    tool_names = [
        line.split("def ")[1].split("(")[0]
        for block in payments.split("@server.tool")[1:]
        for line in block.splitlines()
        if line.strip().startswith("def ")
    ][:2]
    assert tool_names == ["create_payment", "get_payment_status"]
    assert "bank_decision" not in payments.split("# --- bank simulation")[0].replace("def bank_decision", "")


def test_get_rag_accepts_a_collection_so_use_cases_do_not_share_one_index():
    """Regression: a long-running app held an older get_rag() without this argument and failed on the pension page."""
    import inspect

    from ai_chat_2026_12.bootstrap import get_rag
    from ai_chat_2026_12.pension import knowledge

    assert "collection" in inspect.signature(get_rag.__wrapped__).parameters
    assert knowledge.COLLECTION != "DocumentChunksStrandsAgenticRag"
