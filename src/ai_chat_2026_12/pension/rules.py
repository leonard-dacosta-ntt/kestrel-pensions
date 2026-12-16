"""Business rules for the pension assistant demo: the single source of truth.

Everything here is FICTIONAL and ILLUSTRATIVE (not tax, legal or financial advice). Money, relief, limits, shares and
risk scores are computed here, by deterministic code, never by the language model. Rule ids (BR-n) match
docs/pension-assistant-requirements.md.
"""

from __future__ import annotations

from datetime import date
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from typing import Any

# --- One-off contributions (BR-1 to BR-3, BR-9) -------------------------------------------------------------------
MIN_PAYMENT = Decimal("100.00")  # BR-1: net amount the member pays
MAX_PAYMENT = Decimal("10000.00")  # BR-1
RELIEF_RATE = Decimal("0.25")  # BR-2: illustrative relief, 25% of the net amount
ANNUAL_LIMIT_GROSS = Decimal("40000.00")  # BR-3: gross personal contributions per tax year

# --- Nominations (BR-10 to BR-12) ---------------------------------------------------------------------------------
MAX_BENEFICIARIES = 5
RELATIONSHIPS = ("spouse", "civil partner", "child", "parent", "sibling", "other")
ADULT_AGE = 18

# --- Verification scoring (section 4.3) ---------------------------------------------------------------------------
RECENT_DETAILS_DAYS = 14
NEW_ACCOUNT_DAYS = 7
LARGE_PAYMENT_NET = Decimal("5000.00")
POINTS_RECENT_DETAILS = 35
POINTS_NEW_ACCOUNT = 30
POINTS_LARGE_PAYMENT = 15
POINTS_REPLACES_ALL = 20
MEDIUM_FROM = 30
HIGH_FROM = 60

FACTOR_RECENT_DETAILS = "details changed in last 14 days"
FACTOR_NEW_ACCOUNT = "payment account linked in last 7 days"
FACTOR_LARGE_PAYMENT = "net payment above £5,000"
FACTOR_REPLACES_ALL = "replaces all beneficiaries"


def money(value: Decimal | float | int | str) -> Decimal:
    """Round to two decimals (BR-9)."""
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def calculate_contribution(net_amount: float, gross_ytd: float) -> dict[str, Any]:
    """Check a one-off payment against BR-1 and BR-3 and work out relief and gross (BR-2).

    ``net_amount`` is what the member pays; ``gross_ytd`` is the gross already contributed this tax year.
    """
    net = money(net_amount)
    ytd = money(gross_ytd)
    relief = money(net * RELIEF_RATE)
    gross = net + relief
    annual_after = ytd + gross

    remaining_gross = max(ANNUAL_LIMIT_GROSS - ytd, Decimal("0"))
    by_annual = (remaining_gross / (Decimal("1") + RELIEF_RATE)).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
    max_net = min(MAX_PAYMENT, by_annual)
    if max_net < MIN_PAYMENT:
        max_net = Decimal("0.00")

    rule_failed = None
    message = "The payment is within the limits."
    if net < MIN_PAYMENT:
        rule_failed = "BR-1"
        message = f"The minimum one-off payment is £{MIN_PAYMENT:,.2f}."
    elif net > MAX_PAYMENT:
        rule_failed = "BR-1"
        message = f"The maximum one-off payment is £{MAX_PAYMENT:,.2f}."
    elif annual_after > ANNUAL_LIMIT_GROSS:
        rule_failed = "BR-3"
        message = (
            f"This would take contributions this tax year to £{annual_after:,.2f}, above the "
            f"£{ANNUAL_LIMIT_GROSS:,.2f} limit. The most you can pay in now is £{max_net:,.2f}."
        )

    return {
        "valid": rule_failed is None,
        "net": float(net),
        "relief": float(relief),
        "gross": float(gross),
        "annual_total_after": float(annual_after),
        "annual_limit": float(ANNUAL_LIMIT_GROSS),
        "max_payable_net": float(max_net),
        "rule_failed": rule_failed,
        "message": message,
    }


def age_on(date_of_birth: date, today: date) -> int:
    """Whole years between a date of birth and `today`."""
    years = today.year - date_of_birth.year
    if (today.month, today.day) < (date_of_birth.month, date_of_birth.day):
        years -= 1
    return years


def validate_nomination(nominations: list[dict[str, Any]], today: date | None = None) -> dict[str, Any]:
    """Validate a complete beneficiary list against BR-10 to BR-12.

    Each item needs ``name``, ``relationship``, ``date_of_birth`` (YYYY-MM-DD) and ``share_percent``.
    ``valid`` means "no errors"; ``needs_review`` means a colleague must look at it (a beneficiary under 18) and the
    change must NOT be applied automatically.
    """
    today = today or date.today()
    errors: list[str] = []
    needs_review = False

    if not isinstance(nominations, list) or not 1 <= len(nominations) <= MAX_BENEFICIARIES:
        count = len(nominations) if isinstance(nominations, list) else 0
        return {
            "valid": False,
            "errors": [f"Nominate between 1 and {MAX_BENEFICIARIES} beneficiaries (got {count})."],
            "needs_review": False,
        }

    seen: set[str] = set()
    total = 0
    for i, item in enumerate(nominations, start=1):
        label = f"Beneficiary {i}"
        name = str(item.get("name", "")).strip()
        if not name:
            errors.append(f"{label}: full name is required.")
        else:
            label = name
            if name.lower() in seen:
                errors.append(f"{name}: listed more than once.")
            seen.add(name.lower())

        relationship = str(item.get("relationship", "")).strip().lower()
        if relationship not in RELATIONSHIPS:
            errors.append(f"{label}: relationship must be one of {', '.join(RELATIONSHIPS)}.")

        dob_text = item.get("date_of_birth")
        try:
            dob = date.fromisoformat(str(dob_text))
            if dob > today:
                errors.append(f"{label}: date of birth is in the future.")
            elif age_on(dob, today) < ADULT_AGE:
                needs_review = True
        except TypeError, ValueError:
            errors.append(f"{label}: date of birth is required (YYYY-MM-DD).")

        share = item.get("share_percent")
        if isinstance(share, bool) or not isinstance(share, (int, float)) or share <= 0 or float(share) != int(share):
            errors.append(f"{label}: share must be a whole percentage above 0.")
        else:
            total += int(share)

    if not errors and total != 100:
        errors.append(f"Shares total {total}%, they must total exactly 100%.")

    return {"valid": not errors, "errors": errors, "needs_review": needs_review and not errors}


def replaces_all_beneficiaries(current: list[dict[str, Any]], proposed: list[dict[str, Any]]) -> bool:
    """True if the proposal removes every existing nominee (used by verification)."""
    current_names = {str(n.get("name", "")).strip().lower() for n in current}
    proposed_names = {str(n.get("name", "")).strip().lower() for n in proposed}
    return bool(current_names) and current_names.isdisjoint(proposed_names)


def score_change_risk(
    details_changed_days_ago: int | None,
    newest_account_linked_days_ago: int | None,
    net_amount: float,
    replaces_all: bool,
    vulnerability_flag: bool = False,
) -> dict[str, Any]:
    """Verification scoring (section 4.3). Returns score, level, factors, vulnerability and the recommended action."""
    score = 0
    factors: list[str] = []
    if details_changed_days_ago is not None and details_changed_days_ago < RECENT_DETAILS_DAYS:
        score += POINTS_RECENT_DETAILS
        factors.append(FACTOR_RECENT_DETAILS)
    if newest_account_linked_days_ago is not None and newest_account_linked_days_ago < NEW_ACCOUNT_DAYS:
        score += POINTS_NEW_ACCOUNT
        factors.append(FACTOR_NEW_ACCOUNT)
    if money(net_amount) > LARGE_PAYMENT_NET:
        score += POINTS_LARGE_PAYMENT
        factors.append(FACTOR_LARGE_PAYMENT)
    if replaces_all:
        score += POINTS_REPLACES_ALL
        factors.append(FACTOR_REPLACES_ALL)
    score = min(score, 100)

    level = "high" if score >= HIGH_FROM else "medium" if score >= MEDIUM_FROM else "low"
    if vulnerability_flag or level == "high":
        action = "escalate"
    elif level == "medium":
        action = "flag"
    else:
        action = "proceed"
    return {
        "score": score,
        "level": level,
        "factors": factors,
        "vulnerability": bool(vulnerability_flag),
        "action": action,
    }
