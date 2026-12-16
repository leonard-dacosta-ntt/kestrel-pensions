"""Tests for the Case queue badge: what counts as unread, how it is drawn, and that the menu shows it and updates."""

from streamlit.testing.v1 import AppTest

from ai_chat_2026_12.pension.audit import CaseQueue
from ai_chat_2026_12.ui.menu import MAX_SHOWN, REFRESH_SECONDS, badge_html
from ai_chat_2026_12.ui.pension_state import clear_logs, get_logs


def case(queue: CaseQueue, member_id="M-002", case_type="escalation") -> dict:
    return queue.add(case_type, member_id, "Riley Chen", "needs review", "summary")


# ---- what "unread" means ---------------------------------------------------------------------------------------------
def test_a_new_case_is_unread_and_stops_being_unread_when_a_colleague_acknowledges_it():
    queue = CaseQueue()
    first, second = case(queue, "M-002"), case(queue, "M-003", "vulnerability")
    assert queue.unread_count() == 2
    queue.acknowledge(first["case_id"], by="Drew Reviewer")
    assert queue.unread_count() == 1
    queue.decide(second["case_id"], "resolved", "Quinn Reviewer")
    assert queue.unread_count() == 0


def test_a_replaced_case_is_not_counted_twice():
    queue = CaseQueue()
    case(queue)
    case(queue)  # the same member and type again: the first one is superseded
    assert queue.unread_count() == 1


def test_an_empty_queue_has_nothing_unread():
    assert CaseQueue().unread_count() == 0


# ---- the badge ---------------------------------------------------------------------------------------------------------
def test_nothing_is_drawn_when_there_are_no_unread_cases():
    assert badge_html(0) == "" and badge_html(-1) == ""


def test_the_badge_shows_the_count_and_says_it_in_words_for_screen_readers():
    html = badge_html(3)
    assert ">3<" in html and 'class="menu-badge"' in html
    assert 'aria-label="3 unread"' in html and 'title="3 unread"' in html


def test_a_large_count_is_capped_so_the_badge_stays_small():
    assert f">{MAX_SHOWN}+<" in badge_html(MAX_SHOWN + 1)
    assert 'aria-label="25 unread"' in badge_html(25), "the exact number is still given in words"


def test_the_menu_refreshes_by_itself_every_few_seconds():
    assert 0 < REFRESH_SECONDS <= 10


# ---- the whole app ---------------------------------------------------------------------------------------------------
def sidebar_html(at: AppTest) -> str:
    return " ".join(m.value for m in at.sidebar.markdown)


def test_the_menu_item_shows_the_unread_count_and_follows_new_cases():
    clear_logs()
    queue = get_logs()["cases"]
    at = AppTest.from_file(
        str(__import__("pathlib").Path(__file__).resolve().parents[1] / "app.py"), default_timeout=90
    ).run()
    assert not at.exception, [e.value for e in at.exception]
    assert "menu-badge" not in sidebar_html(at), "no badge while nothing is unread"

    case(queue)
    case(queue, "M-003", "vulnerability")
    at.run()  # the menu re-runs on its timer in the browser; here we re-run by hand
    assert ">2<" in sidebar_html(at) and 'aria-label="2 unread"' in sidebar_html(at)

    queue.acknowledge("C-001", by="Drew Reviewer")
    at.run()
    assert ">1<" in sidebar_html(at)

    queue.acknowledge("C-002", by="Drew Reviewer")
    at.run()
    assert "menu-badge" not in sidebar_html(at), "the badge disappears when everything has been read"
    clear_logs()
