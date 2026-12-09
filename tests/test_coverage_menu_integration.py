import curses
from contextlib import closing

import pytest

from ham_lme import menu
from ham_lme.database import connect
from ham_lme.engine import select_questions
from ham_lme.session import create_session, next_question, submit


class Screen:
    encoding = "utf-8"

    def __init__(self, keys):
        self.keys = iter(keys)
        self.history = []
        self.erase()

    def getmaxyx(self):
        return 24, 100

    def keypad(self, enabled):
        pass

    def erase(self):
        self.lines = []

    def addnstr(self, y, x, text, n, attr=0):
        self.lines.append(text[:n])

    def refresh(self):
        self.history.append(tuple(self.lines))

    def get_wch(self):
        return next(self.keys)


@pytest.mark.parametrize("keys,pools", [
    (["\n"], ("T", "G", "E")),
    ([curses.KEY_DOWN, "\n"], ("T",)),
    ([curses.KEY_DOWN, curses.KEY_DOWN, "\n"], ("G",)),
])
def test_populated_coverage_menu_selects_real_scope(sample_db, monkeypatch, keys, pools):
    # Test-only fixture: no official data download, no production DB access.
    with closing(connect(sample_db)) as db, db:
        db.execute("UPDATE pool SET synthetic=0")
    questions = select_questions(sample_db, 2, ("T",))
    sid = create_session(sample_db, questions)
    position, _ = next_question(sample_db, sid)
    submit(sample_db, sid, position, "AG", 1.0)
    calls = []
    monkeypatch.setattr(menu, "new_exam",
                        lambda path_screen, path, **kw: calls.append(kw) or (sid, {}))
    screen = Screen(keys)
    assert menu.show_coverage(screen, sample_db) == (sid, {})
    assert calls == [dict(pools=pools, coverage=True, saved_result=menu._SAVED)]
    assert any("T: Practiced: 10% | Exam coverage: 20%" in line
               for line in screen.history[0])
    assert any("G: Practiced: 0% | Exam coverage: 0%" in line
               for line in screen.history[0])


@pytest.mark.parametrize("expired", [False, True])
def test_empty_coverage_explains_no_eligible_pools(sample_db, monkeypatch, expired):
    if expired:
        with closing(connect(sample_db)) as db, db:
            db.execute("UPDATE pool SET synthetic=0, effective_to='2020-01-01'")
    monkeypatch.setattr(menu, "new_exam",
                        lambda *a, **kw: pytest.fail("started examination"))
    screen = Screen(["\n"])
    assert menu.show_coverage(screen, sample_db) is None
    text = " ".join(screen.history[0])
    assert "No currently eligible official questions" in text
    assert "pool status" in text
