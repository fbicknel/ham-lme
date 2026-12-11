from contextlib import closing
import pytest
from ham_lme import tui
from ham_lme.database import connect
from ham_lme.engine import select_questions
from ham_lme.session import (create_session, next_question, submit, session_status,
    session_checkpoint, rollback_session, mastery_report, load_attempts)


@pytest.fixture(autouse=True)
def mock_graphical_preflight(monkeypatch):
    monkeypatch.setattr(tui.DesktopViewer, "check_available", lambda self: None)


def answer(path, sid, correct=True):
    pos, q = next_question(path, sid)
    letter = next(d for d, c in zip("ABCD", q.choices)
                  if (c[0] == q.correct_choice) == correct)
    submit(path, sid, pos, letter + "C", 1)


def snapshot(path):
    with closing(connect(path)) as db:
        return {table: sorted(tuple(r) for r in db.execute("SELECT * FROM " + table))
                for table in ("exam_session", "exam_question", "attempt",
                              "mastery_event", "question_mastery", "adaptive_exam",
                              "adaptive_candidate", "mastery_policy")}


@pytest.mark.parametrize("adaptive", [False, True])
def test_rollback_restores_checkpoint(sample_db, adaptive):
    questions = select_questions(sample_db, 3, "TGE", synthetic=True, seed=42,
                                 as_of="2026-11-27")
    sid = create_session(sample_db, questions, adaptive=adaptive, name="Retained")
    answer(sample_db, sid, correct=not adaptive)
    checkpoint = session_checkpoint(sample_db, sid)
    before = snapshot(sample_db)
    pending = next_question(sample_db, sid)
    answer(sample_db, sid)
    answer(sample_db, sid)
    rollback_session(sample_db, sid, checkpoint)
    assert snapshot(sample_db) == before
    assert next_question(sample_db, sid) == pending
    assert session_status(sample_db, sid)["answered"] == 1
    assert session_status(sample_db, sid)["name"] == "Retained"


@pytest.mark.parametrize("new,discard", [(False,False),(False,True),(True,True)])
def test_interactive_exit(sample_db, monkeypatch, new, discard):
    questions = select_questions(sample_db, 3, "TGE", synthetic=True, seed=42,
                                 as_of="2026-11-27")
    sid = create_session(sample_db, questions)
    if not new:
        answer(sample_db, sid)
    before = snapshot(sample_db)
    def sitting(*args):
        answer(sample_db, sid)
        return "discarded" if discard else None
    monkeypatch.setattr(tui.curses, "wrapper", sitting)
    tui.run(sample_db, sid, new_examination=new)
    if new and discard:
        with closing(connect(sample_db)) as db:
            assert db.execute("SELECT count(*) FROM exam_session WHERE id=?", (sid,)).fetchone()[0] == 0
            assert db.execute("SELECT count(*) FROM attempt").fetchone()[0] == 0
    elif discard:
        assert snapshot(sample_db) == before
    else:
        assert len(load_attempts(sample_db, sid)) == 2


def test_immediate_discard_is_noop(sample_db, monkeypatch):
    questions = select_questions(sample_db, 3, "TGE", synthetic=True, seed=42,
                                 as_of="2026-11-27")
    sid = create_session(sample_db, questions, adaptive=True)
    answer(sample_db, sid, False)
    before = snapshot(sample_db)
    monkeypatch.setattr(tui.curses, "wrapper", lambda *args: "discarded")
    tui.run(sample_db, sid)
    assert snapshot(sample_db) == before


@pytest.mark.parametrize("new", [True, False])
@pytest.mark.parametrize("command", [":q!\n", ":quit!\n", ":q\ny", ":quit\ny"])
def test_save_then_discard_only_later_answers(sample_db, monkeypatch, new, command):
    from unittest.mock import Mock
    questions = select_questions(sample_db, 5, "TGE", synthetic=True, seed=42,
                                 as_of="2026-11-27")
    sid = create_session(sample_db, questions)
    if not new:
        answer(sample_db, sid)
    screen = Mock(encoding="utf-8")
    screen.getmaxyx.return_value = (40, 160)
    screen.getch.side_effect = map(ord, "AC:w\nAC" + command)
    monkeypatch.setattr(tui.curses, "has_colors", lambda: False)
    monkeypatch.setattr(tui.curses, "ACS_VLINE", ord("|"), raising=False)
    monkeypatch.setattr(tui, "interactive_wrapper", lambda fn, *args: fn(screen, *args))
    monkeypatch.setattr(tui, "export_session", lambda *args: pytest.fail("unexpected export"))
    assert tui.run(sample_db, sid, new_examination=new, instant=True) == "discarded"
    assert len(load_attempts(sample_db, sid)) == (1 if new else 2)


def test_confirmed_application_exit_unwinds_menu(sample_db, monkeypatch):
    from ham_lme.menu_commands import QuitApplication
    questions = select_questions(sample_db, 3, "TGE", synthetic=True, seed=42,
                                 as_of="2026-11-27")
    sid = create_session(sample_db, questions)
    answer(sample_db, sid)
    monkeypatch.setattr(tui, "interactive_wrapper", lambda *args: "application")
    with pytest.raises(QuitApplication):
        tui.run(sample_db, sid, menu=True)
    assert len(load_attempts(sample_db, sid)) == 1


def test_timed_cancel_preserves_partial_answer_and_budget(sample_db, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    questions = select_questions(sample_db, 3, "TGE", synthetic=True, seed=42,
                                 as_of="2026-11-27")
    sid = create_session(sample_db, questions)
    clock = [0.0]
    keys = iter("A:q\nnC:wq\n")

    def read():
        key = next(keys)
        if key == "n":
            clock[0] += 90
        return ord(key)

    screen = Mock(encoding="utf-8")
    screen.getmaxyx.return_value = (40, 160)
    screen.getch.side_effect = read
    monkeypatch.setattr(tui, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    monkeypatch.setattr(tui.curses, "has_colors", lambda: False)
    monkeypatch.setattr(tui.curses, "ACS_VLINE", ord("|"), raising=False)
    boundary = tui.ExitBoundary(sample_db, sid, True)
    assert tui._run(screen, sample_db, sid, instant=True, minutes=1, boundary=boundary) is None
    assert len(load_attempts(sample_db, sid)) == 1
    assert not boundary.changed()
