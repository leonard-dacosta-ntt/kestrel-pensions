"""Tests for the scheme-rules PDF: real text on three pages, the right rules on the right pages, and the document
agreeing with the numbers in the code.
"""

from pypdf import PdfReader

from ai_chat_2026_12.pension.knowledge import PDF_PATH
from ai_chat_2026_12.rag.chunking import extract_chunks

TEXT = [p.extract_text() for p in PdfReader(PDF_PATH).pages]


def test_three_real_text_pages():
    assert len(TEXT) == 3 and all(len(t) > 300 for t in TEXT)


def test_rules_are_stated_on_the_right_pages():
    assert "£100" in TEXT[0] and "£10,000" in TEXT[0] and "£40,000" in TEXT[0] and "25%" in TEXT[0]
    assert "100%" in TEXT[1] and "under 18" in TEXT[1] and "expression of wish" in TEXT[1]
    assert "personal advice" in TEXT[2] and "human adviser" in TEXT[2]


def test_the_document_agrees_with_the_code_constants():
    from ai_chat_2026_12.pension import rules

    flat = " ".join(TEXT).replace("\n", " ")
    assert f"£{rules.MIN_PAYMENT:,.0f}" in flat and f"£{rules.MAX_PAYMENT:,.0f}" in flat
    assert f"£{rules.ANNUAL_LIMIT_GROSS:,.0f}" in flat and "25%" in flat
    assert f"between 1 and {rules.MAX_BENEFICIARIES} beneficiaries" in flat


def test_deliberate_gap_withdrawals_and_transfers_are_not_covered():
    flat = " ".join(TEXT).lower()
    assert "withdraw" not in flat and "transfer" not in flat


def test_chunks_keep_page_numbers():
    chunks = extract_chunks(PDF_PATH.read_bytes(), 1000, 200)
    assert {c.page for c in chunks} == {1, 2, 3}
