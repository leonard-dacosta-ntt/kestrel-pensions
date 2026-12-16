"""Generate the fictional scheme-rules PDF used for RAG. Run: poetry run python scripts/make_scheme_pdf.py"""

from pathlib import Path

from fpdf import FPDF

OUT = Path(__file__).resolve().parents[1] / "src" / "ai_chat_2026_12" / "pension" / "scheme_rules.pdf"

TITLE = "Kestrel Pensions: One-off Contributions and Nominations"
NOTE = (
    "Demo scheme rules. This is a fictional document for a software demonstration. All figures are illustrative "
    "and are not tax, legal or financial advice."
)

PAGES: list[list[tuple[str, str]]] = [
    [
        ("H1", "1. Paying in a one-off contribution"),
        (
            "P",
            "1.1 Amount limits. A one-off payment must be between £100 and £10,000. This is the amount you pay "
            "from your own bank account.",
        ),
        (
            "P",
            "1.2 Tax relief illustration. We add an illustrative 25% of the amount you pay. For example, if you pay "
            "£3,000 we add £750, so £3,750 goes into your pension.",
        ),
        (
            "P",
            "1.3 Annual limit. The total paid into your pension in a tax year, including the amount we add, may not "
            "exceed £40,000. If a payment would take you over the limit we cannot accept it, and we will tell you the "
            "most you can pay in.",
        ),
        (
            "P",
            "1.4 Paying from your own account. The payment must come from a bank account that is linked to your "
            "membership and is held in your own name.",
        ),
        (
            "P",
            "1.5 How the payment works. You confirm the payment with us, and then you authorise it with your bank. "
            "We never authorise a payment for you. Until you authorise it at your bank, no money moves.",
        ),
        (
            "P",
            "1.6 If a payment does not complete. If the bank declines the payment, you leave the bank page without "
            "authorising it, or the request expires, no money moves and nothing is added to your pension. To try "
            "again you need to make a new payment request.",
        ),
        (
            "P",
            "1.7 When the money is added. The payment is added to your pension only after your bank confirms that "
            "it has completed.",
        ),
        ("P", "1.8 One request, one payment. Sending the same request twice never pays twice."),
    ],
    [
        ("H1", "2. Nominating beneficiaries"),
        (
            "P",
            "2.1 Who you can nominate. You can nominate between 1 and 5 beneficiaries. Each share is a whole "
            "percentage above 0, and the shares must add up to exactly 100%.",
        ),
        (
            "P",
            "2.2 What we need. For each beneficiary we need a full name, their relationship to you (spouse, civil "
            "partner, child, parent, sibling or other) and their date of birth. Each person can be listed once.",
        ),
        (
            "P",
            "2.3 Beneficiaries under 18. If a beneficiary is under 18, a colleague must review the change because "
            "trust or guardian arrangements may be needed. The assistant cannot apply this kind of change.",
        ),
        (
            "P",
            "2.4 An expression of wish. A nomination tells the scheme administrator who you would like to receive "
            "your pension benefits if you die. It is an expression of wish. The scheme administrator keeps the final "
            "decision.",
        ),
        (
            "P",
            "2.5 Confirming a change. We show you your beneficiaries before and after the change, and the change "
            "takes effect only when you confirm it.",
        ),
        ("H1", "3. Extra checks and extra support"),
        (
            "P",
            "3.1 Extra security checks. We check some requests for signs of fraud, for example recent changes to "
            "your contact details, a newly linked bank account, a large payment, or a request to replace all of your "
            "beneficiaries. If the risk looks medium we show you a warning. If it looks high, we do not process the "
            "request automatically and a colleague reviews it.",
        ),
        (
            "P",
            "3.2 Extra support. If your account has a note that you may need extra support, we pass your request to "
            "a colleague who will contact you. We do not process it automatically.",
        ),
    ],
    [
        ("H1", "4. What the assistant can and cannot do"),
        (
            "P",
            "4.1 Guidance, not advice. The assistant explains these rules and can give neutral illustrations, such "
            "as how the added amount works or how much of your annual limit is left. It does not recommend whether "
            "to pay in, how much to pay in, or who to nominate. That would be personal advice.",
        ),
        (
            "P",
            "4.2 Speaking to a person. You can ask for a colleague at any time. If you would like personal advice we "
            "can arrange for a human adviser to contact you.",
        ),
        ("P", "4.3 Records. We keep a record of confirmations, payments and changes made through the assistant."),
        ("H1", "5. What this document covers"),
        (
            "P",
            "These rules cover one-off contributions and nominating beneficiaries only. Other topics are not covered "
            "by this document.",
        ),
    ],
]


def build() -> None:
    """Write the three-page PDF: the headings and paragraphs in PAGES, one page each."""
    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    for index, blocks in enumerate(PAGES):
        pdf.add_page()
        if index == 0:
            pdf.set_font("Helvetica", "B", 16)
            pdf.multi_cell(0, 9, TITLE, new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "I", 9)
            pdf.multi_cell(0, 5, NOTE, new_x="LMARGIN", new_y="NEXT")
            pdf.ln(4)
        for kind, text in blocks:
            if kind == "H1":
                pdf.ln(2)
                pdf.set_font("Helvetica", "B", 13)
                pdf.multi_cell(0, 8, text, new_x="LMARGIN", new_y="NEXT")
            else:
                pdf.set_font("Helvetica", "", 11)
                pdf.multi_cell(0, 6, text, new_x="LMARGIN", new_y="NEXT")
                pdf.ln(1.5)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(OUT))
    print(f"wrote {OUT} ({len(PAGES)} pages)")


if __name__ == "__main__":
    build()
