"""Drive the REAL Streamlit page (headless) with the REAL model: click through every card and the mock bank.

Needs the services running. Usage: poetry run python scripts/run_ui_scenario.py
"""

import sys
import time

import httpx
from streamlit.testing.v1 import AppTest

for url in ("http://127.0.0.1:8001", "http://127.0.0.1:8002"):
    httpx.post(f"{url}/internal/reset", timeout=10)

at = AppTest.from_string(
    "from ai_chat_2026_12.ui import pension_page\npension_page.render()", default_timeout=180
).run()
assert not at.exception, [e.value for e in at.exception]
print("signed in as:", at.selectbox[0].value)

message = (
    "I've had a £3,000 bonus. Please pay it into my pension from my current account ending 4821. Also I got married, "
    "so add my spouse Taylor Morgan, born 3 March 1986, with 60% and keep my sibling Sam on 40%."
)
started = time.time()
at.chat_input[0].set_value(message).run()
steps = []


def heads():
    """The sub-headings currently shown on the page."""
    return [s.value for s in at.subheader]


for _ in range(10):
    assert not at.exception, [e.value for e in at.exception]
    h = heads()
    if "Confirm your payment" in h:
        steps.append("payment card")
        at.button(
            key=next(b.key for b in at.button if b.key and b.key.endswith("-confirm") and "card-" in b.key)
        ).click().run()
    elif any("approve this payment" in x for x in h):
        steps.append("bank panel")
        at.button(key=next(b.key for b in at.button if b.key and b.key.endswith("-auth"))).click().run()
    elif "Confirm your beneficiaries" in h:
        steps.append("nomination card")
        at.button(
            key=next(b.key for b in at.button if b.key and b.key.endswith("-confirm") and "card-" in b.key)
        ).click().run()
    else:
        break

print("steps clicked:", " > ".join(steps), f"({time.time() - started:.0f}s)")
metrics = {m.label: m.value for m in at.metric}
print("pot value now:", metrics.get("Pot value"), "| added this year:", metrics.get("Added this year"))
print("last assistant reply:", " ".join(at.chat_message[-1].markdown[-1].value.split())[:300])
ok = (
    steps == ["payment card", "bank panel", "nomination card"]
    and metrics.get("Pot value") == "£52,000.00"
    and metrics.get("Added this year") == "£8,750.00"
)
print("RESULT:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
