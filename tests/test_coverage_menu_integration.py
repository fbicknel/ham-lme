import curses
import shutil
import textwrap
from contextlib import closing

import pytest

from ham_lme import menu
from ham_lme.database import connect
from ham_lme.engine import select_questions
from ham_lme.session import create_session, next_question, submit


class Screen:
    encoding = "utf-8"

    def __init__(self, keys, size=(24, 100)):
        self.keys = iter(keys)
        self.size = size
        self.history = []
        self.erase()

    def getmaxyx(self):
        return self.size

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
@pytest.mark.parametrize("size", [(24, 100), (8, 36)])
def test_empty_coverage_explains_no_eligible_pools(sample_db, monkeypatch, expired, size):
    if expired:
        with closing(connect(sample_db)) as db, db:
            db.execute("UPDATE pool SET synthetic=0, effective_to='2020-01-01'")
    monkeypatch.setattr(menu, "new_exam",
                        lambda *a, **kw: pytest.fail("started examination"))
    # Choose a real path that deliberately wraps "pool status" across rows,
    # independently of the runner's username or pytest temporary directory.
    inside = min(size[1]-1, 72)-2
    for length in range(1, 2*inside+1):
        path = sample_db.with_name("x"*length + ".db")
        message = ("No currently eligible official questions in this database. "
                   f"Database: {path}. Check the installed pools and their effective dates "
                   "with ham-lme pool status, using the same database.")
        wrapped = textwrap.wrap(message, width=inside)
        if any(line.endswith(" pool") and following.startswith("status,")
               for line, following in zip(wrapped, wrapped[1:])):
            break
    else:
        pytest.fail("Could not construct a path exercising wrapped command text")
    shutil.copyfile(sample_db, path)

    # Scroll a row at a time so even a phrase crossing a page boundary is
    # visible together in at least one frame. Ignore decorative draw calls.
    screen = Screen([curses.KEY_DOWN]*len(wrapped)+["\n"], size=size)
    assert menu.show_coverage(screen, path) is None
    frames = [" ".join(" ".join(line for line in frame
                                if line.strip() != "│").split())
              for frame in screen.history]
    assert any("No currently eligible official questions" in text for text in frames)
    assert any("pool status" in text for text in frames)


@pytest.mark.parametrize("keys", [["\n"], [curses.KEY_DOWN, "\n"]])
def test_fresh_coverage_scope_explains_empty_focus(sample_db, monkeypatch, keys):
    with closing(connect(sample_db)) as db, db:
        db.execute("UPDATE pool SET synthetic=0")
    monkeypatch.setattr(menu, "edit_form",
                        lambda *a, **kw: pytest.fail("opened configuration"))
    monkeypatch.setattr(menu, "create_session",
                        lambda *a, **kw: pytest.fail("created examination"))
    screen = Screen(keys + ["\n", "\x1b"])
    assert menu.show_coverage(screen, sample_db) is None
    frames = [" ".join(" ".join(line for line in frame
                                if line.strip() != "│").split())
              for frame in screen.history]
    assert any("No weak questions or due retention reviews" in text for text in frames)
    assert any("Standard adaptive examination" in text for text in frames)
    assert "Repertoire coverage" in frames[-1]


def test_coverage_with_weak_evidence_retains_study_options(sample_db, monkeypatch):
    with closing(connect(sample_db)) as db, db:
        db.execute("UPDATE pool SET synthetic=0")
    q = select_questions(sample_db, 1, "T", seed=1)[0]
    sid = create_session(sample_db, [q], adaptive=True)
    position, presented = next_question(sample_db, sid)
    wrong = next(d for d, c in zip("ABCD", presented.choices)
                 if c[0] != presented.correct_choice)
    submit(sample_db, sid, position, wrong + "C", 5)
    configured = []
    monkeypatch.setattr(menu, "edit_form",
                        lambda *a, **kw: configured.append(True))
    monkeypatch.setattr(menu, "create_session",
                        lambda *a, **kw: pytest.fail("created examination"))
    screen = Screen(["\n", "\n", "\x1b", "\x1b"])
    assert menu.show_coverage(screen, sample_db) is None
    assert configured == [True]
    assert any("Weak questions" in line for frame in screen.history for line in frame)
