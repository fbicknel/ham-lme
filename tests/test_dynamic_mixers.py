import curses
from contextlib import closing
from unittest.mock import Mock

import pytest

from ham_lme.database import connect
from ham_lme.engine import select_questions
from ham_lme.mastery import Policy
from ham_lme.session import (
    create_session, next_question, submit, pending_mixer, decide_mixer,
    mastery_report, session_status, session_checkpoint, rollback_session,
    latest_unfinished, discard_session,
)


def population(path, count=20):
    return select_questions(path, count, "TG", synthetic=True, seed=42,
                            as_of="2026-11-27", shuffle_answers=False)


def respond(path, sid, correct=True):
    position, q = next_question(path, sid)
    letter = next(d for d, c in zip("ABCD", q.choices)
                  if (c[0] == q.correct_choice) == correct)
    submit(path, sid, position, letter + "R", 1)
    return q.id


def focused(path, questions, policy=Policy()):
    return create_session(path, questions[:1], wider=questions[1:],
                          adaptive=True, focused=True, mastery_policy=policy,
                          shuffle_answers=False)


def test_single_target_full_spacing_without_repeated_mixers(sample_db):
    questions = population(sample_db)
    sid = focused(sample_db, questions)
    target = questions[0].id
    assert respond(sample_db, sid, False) == target
    history = [target]
    while next_question(sample_db, sid):
        history.append(respond(sample_db, sid))
        assert len(history) <= 20
    assert [i + 1 for i, qid in enumerate(history) if qid == target] == [1, 3, 6, 11, 20]
    mixers = [qid for qid in history if qid != target]
    assert len(set(mixers)) == len(mixers) == 15
    assert set(history) <= {q.id for q in questions}
    assert mastery_report(sample_db, sid)["outcome"] == "mastered"
    assert session_status(sample_db, sid)["completed"]
    assert pending_mixer(sample_db, sid) is None


def test_no_mixers_when_target_satisfied(sample_db):
    sid = focused(sample_db, population(sample_db))
    respond(sample_db, sid)
    assert next_question(sample_db, sid) is None
    assert session_status(sample_db, sid)["answered"] == 1
    assert mastery_report(sample_db, sid)["external"]["population"] == 0


def test_repertoire_exhaustion_allows_reuse(sample_db):
    questions = population(sample_db, 2)
    sid = focused(sample_db, questions, Policy((1, 2)))
    assert respond(sample_db, sid, False) == questions[0].id
    assert [respond(sample_db, sid) for _ in range(5)] == [
        questions[i].id for i in (1, 0, 1, 1, 0)]
    assert session_status(sample_db, sid)["completed"]


def test_no_repertoire_alternative_preserves_spacing(sample_db):
    sid = focused(sample_db, population(sample_db, 1))
    respond(sample_db, sid, False)
    assert mastery_report(sample_db, sid)["outcome"] == "spacing_blocked"


@pytest.mark.parametrize("reinforce", [False, True])
def test_mixer_decision_and_natural_completion(sample_db, reinforce):
    questions = population(sample_db, 4)
    sid = focused(sample_db, questions, Policy((1,)))
    respond(sample_db, sid, False)
    mixer = respond(sample_db, sid, False)
    assert mixer != questions[0].id
    assert next_question(sample_db, sid) is None
    assert latest_unfinished(sample_db) == sid
    assert not session_status(sample_db, sid)["completed"]
    assert pending_mixer(sample_db, sid) == 1
    with closing(connect(sample_db)) as db:
        assert db.execute("SELECT status FROM question_mastery WHERE question_id=?",
                          (mixer,)).fetchone()[0] == "reinforcing"
    decide_mixer(sample_db, sid, 1, reinforce)
    assert pending_mixer(sample_db, sid) is None
    with pytest.raises(ValueError):
        decide_mixer(sample_db, sid, 1, reinforce)
    assert respond(sample_db, sid) == questions[0].id
    if reinforce:
        assert respond(sample_db, sid) == mixer
    assert next_question(sample_db, sid) is None
    assert session_status(sample_db, sid)["completed"]
    report = mastery_report(sample_db, sid)
    assert report["outcome"] == "mastered"
    assert report["outstanding"] == []
    with closing(connect(sample_db)) as db:
        assert db.execute("SELECT decision FROM adaptive_mixer WHERE session_id=? AND position=1",
                          (sid,)).fetchone()[0] == ("reinforce" if reinforce else "defer")
        assert db.execute("SELECT status FROM question_mastery WHERE question_id=?",
                          (mixer,)).fetchone()[0] == ("mastered" if reinforce else "reinforcing")


def test_pending_decision_checkpoint_and_discard(sample_db):
    sid = focused(sample_db, population(sample_db, 3), Policy((1,)))
    respond(sample_db, sid, False)
    before_answer = session_checkpoint(sample_db, sid)
    original_mixer = next_question(sample_db, sid)
    respond(sample_db, sid, False)
    pending = session_checkpoint(sample_db, sid)
    decide_mixer(sample_db, sid, 1, True)
    respond(sample_db, sid)
    rollback_session(sample_db, sid, pending)
    assert pending_mixer(sample_db, sid) == 1
    assert next_question(sample_db, sid) is None
    rollback_session(sample_db, sid, before_answer)
    assert pending_mixer(sample_db, sid) is None
    assert next_question(sample_db, sid) == original_mixer
    discard_session(sample_db, sid)
    with closing(connect(sample_db)) as db:
        assert not db.execute("SELECT * FROM adaptive_mixer").fetchall()
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_deferred_mixer_not_repeated_while_fresh_exists(sample_db):
    sid = focused(sample_db, population(sample_db, 5), Policy((1, 2)))
    respond(sample_db, sid, False)
    first = respond(sample_db, sid, False)
    decide_mixer(sample_db, sid, 1, False)
    respond(sample_db, sid)
    second = respond(sample_db, sid)
    third = respond(sample_db, sid)
    assert len({first, second, third}) == 3
    respond(sample_db, sid)
    assert session_status(sample_db, sid)["completed"]


@pytest.mark.parametrize("keys,expected", [
    ([ord("q"), ord("A"), 10], False),
    ([curses.KEY_LEFT, 10], True),
    ([curses.KEY_LEFT, curses.KEY_RIGHT, 10], False),
    ([curses.KEY_LEFT, 27], False),
    ([ord("y")], True),
    ([ord("Y")], True),
    ([ord("n")], False),
    ([ord("N")], False),
    ([curses.KEY_LEFT, ord("n")], False),
    ([curses.KEY_RIGHT, ord("Y")], True),
])
def test_modal_exclusive_keys(keys, expected):
    from ham_lme import tui
    screen = Mock()
    screen.getmaxyx.return_value = (24, 80)
    screen.getch.side_effect = keys
    assert tui.reinforcement_choice(screen) is expected
    assert screen.getch.call_count == len(keys)
    assert any("Incorrect supplementary question" in str(call)
               for call in screen.addnstr.call_args_list)


def test_resume_modal_excludes_elapsed_time(sample_db, monkeypatch, tmp_path):
    from ham_lme import tui
    questions = population(sample_db, 3)
    sid = focused(sample_db, questions, Policy((1,)))
    respond(sample_db, sid, False)
    respond(sample_db, sid, False)
    clock = [0.0]
    monkeypatch.setattr(tui.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(curses, "has_colors", lambda: False)
    monkeypatch.setattr(tui, "export_session", lambda *a: tmp_path / "export.json")
    answer = next(d for d, c in zip("ABCD", sorted(questions[0].choices))
                  if c[0] == questions[0].correct_choice)
    keys = iter([(100.0, 10), (101.0, ord(answer)), (102.0, ord("R")), (103.0, 17)])
    screen = Mock()
    screen.getmaxyx.return_value = (30, 100)
    screen.encoding = "utf-8"

    def key():
        clock[0], value = next(keys)
        return value

    screen.getch.side_effect = key
    assert tui._run(screen, sample_db, sid, instant=True, minutes=1) == "completed"
    assert session_status(sample_db, sid)["completed"]
    assert pending_mixer(sample_db, sid) is None


@pytest.mark.parametrize("confidence", ["E", "G"])
def test_correct_nonqualifying_mixer_revokes_mastery_without_modal(sample_db, confidence):
    questions = population(sample_db, 2)
    target, mixer = questions
    prior = create_session(sample_db, [mixer])
    respond(sample_db, prior)
    sid = focused(sample_db, questions, Policy((1,)))
    assert respond(sample_db, sid, False) == target.id
    position, q = next_question(sample_db, sid)
    assert q.id == mixer.id
    letter = next(d for d, c in zip("ABCD", q.choices) if c[0] == q.correct_choice)
    assert submit(sample_db, sid, position, letter + confidence, 1).correct
    assert pending_mixer(sample_db, sid) is None
    assert respond(sample_db, sid) == target.id
    assert session_status(sample_db, sid)["completed"]
    assert mastery_report(sample_db, sid)["outcome"] == "mastered"
    with closing(connect(sample_db)) as db:
        assert db.execute("SELECT status,level FROM question_mastery WHERE question_id=?",
                          (mixer.id,)).fetchone()[:] == ("reinforcing", 0)
