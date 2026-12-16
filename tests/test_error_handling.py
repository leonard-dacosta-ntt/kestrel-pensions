"""Tests for how failures are handled: malformed requests get a clear 400, failures are logged instead of swallowed,
and the Chat and RAG pages explain a failed model call in plain words instead of crashing.

None of these needs a running service or a model.
"""

import logging
from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient
from streamlit.testing.v1 import AppTest

from ai_chat_2026_12.pension.mock_data import fresh_members
from ai_chat_2026_12.services.payments_mcp.server import build_server as build_payments
from ai_chat_2026_12.services.payments_mcp.service import PaymentService
from ai_chat_2026_12.services.pension_mcp.server import build_server as build_pension
from ai_chat_2026_12.ui.components import explain_failure, failure_reason


# ---- the web routes answer 400, not 500 -------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def payments_client():
    """The payments service's web app, driven in-process. Server errors come back as 500 instead of raising."""
    with TestClient(build_payments().streamable_http_app(), raise_server_exceptions=False) as client:
        yield client


@pytest.fixture(scope="module")
def pension_client():
    """The pension service's web app, driven in-process."""
    with TestClient(build_pension().streamable_http_app(), raise_server_exceptions=False) as client:
        yield client


@pytest.mark.parametrize("body", ["not json", "[1, 2]", '"text"'])
def test_the_bank_route_rejects_a_body_that_is_not_a_json_object(payments_client, body):
    response = payments_client.post("/bank/x/decision", content=body)
    assert response.status_code == 400 and response.json()["error"] == "BAD_REQUEST"


def test_the_bank_route_still_reports_an_unknown_session_normally(payments_client):
    response = payments_client.post("/bank/nope/decision", json={"decision": "authorise"})
    assert response.status_code == 200 and response.json()["error"] == "SESSION_NOT_FOUND"


@pytest.mark.parametrize("path", ["/internal/contribution-completed", "/internal/apply-reviewed-nominations"])
@pytest.mark.parametrize("body", ["not json", "[]", "{}"])
def test_the_internal_pension_routes_reject_a_malformed_or_incomplete_body(pension_client, path, body):
    response = pension_client.post(path, content=body)
    assert response.status_code == 400 and response.json()["error"] == "BAD_REQUEST"


def test_a_field_of_the_wrong_type_is_a_400_too(pension_client):
    body = {"payment_id": "p", "member_id": "M-001", "net": "lots", "relief": 1, "gross": 1}
    assert pension_client.post("/internal/contribution-completed", json=body).status_code == 400


# ---- failures are logged, not swallowed -------------------------------------------------------------------------------
def test_a_failed_allowance_lookup_is_logged_with_its_cause(caplog):
    def down(_):
        """An allowance lookup that fails."""
        raise RuntimeError("pension service unreachable")

    with caplog.at_level(logging.WARNING, logger="payments"):
        result = PaymentService(allowance_lookup=down).create_payment("M-001", "A-4821", 500, "k")
    assert result["error"] == "ALLOWANCE_UNAVAILABLE"
    assert "annual allowance" in caplog.text and "pension service unreachable" in caplog.text


def test_a_failed_completion_notification_is_logged_and_retried(caplog):
    calls = []

    def flaky(payload):
        """Fails the first time, works after."""
        calls.append(payload)
        if len(calls) == 1:
            raise RuntimeError("no route to pension service")

    members = fresh_members()
    svc = PaymentService(members=members, notify=flaky)
    payment = svc.create_payment("M-001", "A-4821", 500, "k")
    with caplog.at_level(logging.WARNING, logger="payments"):
        svc.bank_decision(payment["bank_session"], "authorise")
    assert "will retry" in caplog.text and "no route to pension service" in caplog.text
    svc.get_payment_status(payment["payment_id"])
    assert len(calls) == 2, "the next status read retried the notification"


# ---- plain-language failure messages ---------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        (TimeoutError("Request timed out."), "did not answer in time"),
        (type("APITimeoutError", (Exception,), {})("slow"), "did not answer in time"),
        (type("APIConnectionError", (Exception,), {})("refused"), "could not reach the AI service"),
        (ValueError("anything else"), "Something went wrong"),
    ],
)
def test_the_failure_reason_is_plain_and_specific(exc, expected):
    assert expected in failure_reason(exc)


def test_the_explanation_says_to_retry_and_names_the_technical_cause():
    text = explain_failure(TimeoutError("Request timed out."))
    assert "try again" in text and "TimeoutError" in text


# ---- the pages stay usable ---------------------------------------------------------------------------------------------
def test_the_chat_page_explains_a_failed_model_call_instead_of_showing_raw_errors():
    script = """
from ai_chat_2026_12.ui import chat_page

def boom(messages):
    raise TimeoutError("Request timed out.")

chat_page.stream_reply = boom
chat_page.render()
"""
    at = AppTest.from_string(script, default_timeout=30).run()
    at.chat_input[0].set_value("hello").run()
    assert not at.exception, [e.value for e in at.exception]
    reply = at.session_state["chat_messages"][-1]
    assert reply["role"] == "assistant"
    assert "did not answer in time" in reply["content"] and "Request failed" not in reply["content"]


def test_the_rag_page_explains_a_failed_question_and_drops_the_half_finished_agent():
    script = """
from types import SimpleNamespace
from ai_chat_2026_12.ui import rag_page

class Rag:
    def count(self): return 1
    def sample(self, n): return [{"page": 1, "text": "t", "vector": [0.1], "uuid": "u"}]
    def search_text(self, q): return "chunk"

class Agent:
    def __call__(self, question):
        raise TimeoutError("Request timed out.")

rag_page.get_rag = lambda: Rag()
rag_page.build_agent = lambda rag, settings: Agent()
rag_page.render()
"""
    at = AppTest.from_string(script, default_timeout=30)
    at.session_state["rag_indexed_file"] = "doc.pdf"
    at.run()
    at.chat_input[0].set_value("What is in it?").run()
    assert not at.exception, [e.value for e in at.exception]
    assert "did not answer in time" in at.session_state["rag_messages"][-1]["content"]
    assert "rag_agent" not in at.session_state, "a fresh agent is built next time"
    assert at.session_state["rag_messages"][-1]["role"] == "assistant"


def test_the_rag_page_explains_a_failed_upload_instead_of_crashing(monkeypatch):
    from ai_chat_2026_12.ui import rag_page

    class Rag:
        """A vector store whose embedding service is unreachable."""

        def index_pdf(self, data):
            """Fail the way a dropped connection does."""
            raise ConnectionError("embedding service unreachable")

    shown = []
    monkeypatch.setattr(
        rag_page.st, "file_uploader", lambda *a, **k: SimpleNamespace(name="a.pdf", getvalue=lambda: b"x")
    )
    monkeypatch.setattr(rag_page.st, "spinner", lambda *a, **k: __import__("contextlib").nullcontext())
    monkeypatch.setattr(rag_page.st, "error", shown.append)
    monkeypatch.setattr(rag_page.st, "session_state", {rag_page.INDEXED_FILE: None})
    rag_page._upload(Rag())
    assert len(shown) == 1 and "Could not index a.pdf" in shown[0] and "could not reach the AI service" in shown[0]
