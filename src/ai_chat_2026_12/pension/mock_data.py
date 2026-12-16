"""Fictional members for the demo ("Kestrel Pensions"). All people, accounts and amounts are invented.

Dates are RELATIVE ("days ago") so the demo behaves the same on any day.
"""

from __future__ import annotations

import copy
from typing import Any

_MEMBERS: dict[str, dict[str, Any]] = {
    "M-001": {
        "member_id": "M-001",
        "name": "Alex Morgan",
        "pension_id": "PP-100234",
        "pot_value": 48250.00,
        "gross_contributions_this_tax_year": 5000.00,
        "details_changed_days_ago": None,
        "vulnerability_flag": False,
        "linked_accounts": [
            {"account_id": "A-4821", "label": "Current ••4821", "holder": "Alex Morgan", "linked_days_ago": 425},
            {"account_id": "A-9915", "label": "Savings ••9915", "holder": "Alex Morgan", "linked_days_ago": 270},
        ],
        "nominations": [
            {"name": "Sam Morgan", "relationship": "sibling", "date_of_birth": "1988-07-21", "share_percent": 100}
        ],
    },
    "M-002": {
        "member_id": "M-002",
        "name": "Riley Chen",
        "pension_id": "PP-100871",
        "pot_value": 12400.00,
        "gross_contributions_this_tax_year": 0.00,
        "details_changed_days_ago": 5,
        "vulnerability_flag": False,
        "linked_accounts": [
            {"account_id": "A-1130", "label": "Current ••1130", "holder": "Riley Chen", "linked_days_ago": 3},
        ],
        "nominations": [
            {"name": "Jo Chen", "relationship": "parent", "date_of_birth": "1960-02-02", "share_percent": 100}
        ],
    },
    "M-003": {
        "member_id": "M-003",
        "name": "Casey Patel",
        "pension_id": "PP-101440",
        "pot_value": 76900.00,
        "gross_contributions_this_tax_year": 2000.00,
        "details_changed_days_ago": None,
        "vulnerability_flag": True,
        "linked_accounts": [
            {"account_id": "A-7702", "label": "Current ••7702", "holder": "Casey Patel", "linked_days_ago": 730},
        ],
        "nominations": [
            {"name": "Robin Patel", "relationship": "spouse", "date_of_birth": "1982-11-30", "share_percent": 100}
        ],
    },
    "M-004": {
        "member_id": "M-004",
        "name": "Dana Okafor",
        "pension_id": "PP-102003",
        "pot_value": 150000.00,
        "gross_contributions_this_tax_year": 38000.00,
        "details_changed_days_ago": None,
        "vulnerability_flag": False,
        "linked_accounts": [
            {"account_id": "A-3345", "label": "Current ••3345", "holder": "Dana Okafor", "linked_days_ago": 1095},
        ],
        "nominations": [
            {"name": "Chris Okafor", "relationship": "spouse", "date_of_birth": "1975-06-15", "share_percent": 100}
        ],
    },
    "M-005": {
        "member_id": "M-005",
        "name": "Jamie Fox",
        "pension_id": "PP-102566",
        "pot_value": 8700.00,
        "gross_contributions_this_tax_year": 0.00,
        "details_changed_days_ago": None,
        "vulnerability_flag": False,
        "linked_accounts": [
            {"account_id": "A-6619", "label": "Current ••6619", "holder": "Jamie Fox", "linked_days_ago": 4},
        ],
        "nominations": [],
    },
}

DEMO_MEMBER_IDS = tuple(_MEMBERS)


def fresh_members() -> dict[str, dict[str, Any]]:
    """A deep copy of the starting data, so each service instance (and each test) gets clean state."""
    return copy.deepcopy(_MEMBERS)
