"""Native confirmation cards and the mock bank panel.

These are NOT model-generated UI: they are rendered from the real tool arguments that the guard hook captured, so a
person always confirms exactly what will run.
"""

from __future__ import annotations

from typing import Any

import streamlit as st

from ai_chat_2026_12.pension import rules

LEVEL_LABEL = {"low": "Low risk", "medium": "Medium risk", "high": "High risk"}


def gbp(value: float) -> str:
    """Format a number as pounds with two decimals, e.g. £1,234.50."""
    return f"£{value:,.2f}"


def _verification_line(reason: dict[str, Any]) -> None:
    """Show the risk level on a card; a medium level gets a visible warning listing its factors."""
    level = reason.get("verification_level", "low")
    factors = reason.get("verification_factors") or []
    if level == "medium":
        st.warning(f"**Extra care: {LEVEL_LABEL[level]}.** " + "; ".join(factors) + ".")
    else:
        st.caption(f"Verification: {LEVEL_LABEL.get(level, level)}")


def payment_card(reason: dict[str, Any], key: str) -> dict[str, Any] | None:
    """Show the payment confirmation. Returns the member's decision when they click, otherwise None."""
    decision: dict[str, Any] | None = None
    with st.container(border=True):
        st.subheader("Confirm your payment")
        a, b, c = st.columns(3)
        a.metric("You pay", gbp(reason["net_amount"]))
        b.metric("Added by the scheme", gbp(reason["relief"]), help="Illustration only: 25% of the amount you pay.")
        c.metric("Total into your pension", gbp(reason["gross"]))
        st.write(f"**From:** {reason['source']}")
        st.write(
            f"**This tax year after payment:** {gbp(reason['annual_total_after'])} of {gbp(reason['annual_limit'])} limit"
        )
        _verification_line(reason)
        st.caption(f"Source: {reason['citation']}. Figures are illustrative, not tax advice.")
        st.info("After you confirm, you will authorise the payment at your bank. No money moves until you do.")

        edit_key = f"{key}-edit"
        if st.session_state.get(edit_key):
            ytd = reason["annual_total_after"] - reason["gross"]
            new_amount = st.number_input(
                "Amount to pay (£)",
                min_value=0.0,
                value=float(reason["net_amount"]),
                step=100.0,
                format="%.2f",
                key=f"{key}-amount",
            )
            check = rules.calculate_contribution(new_amount, ytd)
            if check["valid"]:
                st.caption(f"Adds {gbp(check['relief'])}; total {gbp(check['gross'])}.")
            else:
                st.error(check["message"])
            left, right = st.columns(2)
            if left.button(
                "Confirm edited amount", key=f"{key}-confirm-edit", disabled=not check["valid"], type="primary"
            ):
                decision = {"decision": "edit", "amount": float(new_amount)}
            if right.button("Back", key=f"{key}-back"):
                st.session_state[edit_key] = False
                st.rerun()
        else:
            x, y, z = st.columns(3)
            if x.button("Confirm payment", key=f"{key}-confirm", type="primary"):
                decision = {"decision": "confirm"}
            if y.button("Edit amount", key=f"{key}-edit-btn"):
                st.session_state[edit_key] = True
                st.rerun()
            if z.button("Cancel", key=f"{key}-cancel"):
                decision = {"decision": "cancel"}
    return decision


def nomination_card(reason: dict[str, Any], key: str) -> dict[str, Any] | None:
    """Show before/after beneficiaries. Returns the member's decision when they click, otherwise None."""
    decision: dict[str, Any] | None = None

    def table(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Rows for st.table, with a placeholder row when nobody is nominated."""
        return [
            {
                "Name": r["name"],
                "Relationship": r["relationship"].title(),
                "Born": r["date_of_birth"],
                "Share": f"{r['share_percent']}%",
            }
            for r in rows
        ] or [{"Name": "None nominated", "Relationship": "", "Born": "", "Share": ""}]

    with st.container(border=True):
        st.subheader("Confirm your beneficiaries")
        before, after = st.columns(2)
        before.markdown("**Now**")
        before.table(table(reason["before"]))
        after.markdown("**After this change**")
        after.table(table(reason["after"]))
        _verification_line(reason)
        st.info(reason["note"])
        st.caption(f"Source: {reason['citation']}")
        x, y = st.columns(2)
        if x.button("Confirm change", key=f"{key}-confirm", type="primary"):
            decision = {"decision": "confirm"}
        if y.button("Cancel", key=f"{key}-cancel"):
            decision = {"decision": "cancel"}
    return decision


def bank_panel(pending: dict[str, Any], key: str) -> str | None:
    """The mock bank page. Returns 'authorise', 'decline' or 'abandon' when the member clicks."""
    choice: str | None = None
    with st.container(border=True):
        st.caption("🏦 SIMULATION: this stands in for your own bank's page.")
        st.subheader("Everyday Bank: approve this payment?")
        st.write(f"**Pay:** {gbp(pending['amount'])}")
        st.write("**To:** Kestrel Pensions (personal pension)")
        st.write(f"**From:** {pending['source']}")
        a, b, c = st.columns(3)
        if a.button("Authorise", key=f"{key}-auth", type="primary"):
            choice = "authorise"
        if b.button("Decline", key=f"{key}-decline"):
            choice = "decline"
        if c.button("Close this page", key=f"{key}-abandon", help="Leave without approving"):
            choice = "abandon"
    return choice
