"""Exercise the actual answer transaction and saved presentation boundary."""
from contextlib import closing

import pytest

from ham_lme.database import connect
from ham_lme.mastery import Policy
from ham_lme.scoped_learning import create_scoped_session
from ham_lme.session import next_question, rollback_session, session_checkpoint, submit


def start(path, count=None, **options):
    return create_scoped_session(path, count, ("T",), program_code="amateur-radio",
        synthetic=True, as_of="2026-11-27", seed=7, shuffle_questions=False, **options)


def answer(path, sid, correct=True):
    pos, question = next_question(path, sid)
    letter = next(d for d, c in zip("ABCD", question.choices)
                  if (c[0] == question.correct_choice) == correct)
    submit(path, sid, pos, letter + "C", 1)
    return question.id


@pytest.mark.parametrize("interval", [4, 8])
def test_saved_cadence_over_due_reviews(sample_db, interval, tmp_path, monkeypatch):
    from ham_lme.recommended_settings import save_interval
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    old = start(sample_db, 8, adaptive=True)
    known = {answer(sample_db, old) for _ in range(8)}
    with closing(connect(sample_db)) as db, db:
        db.execute("UPDATE attempt SET answered_at='2020-01-01 00:00:00'")
    sid = start(sample_db, adaptive=True, recommended_interval=interval)
    first = answer(sample_db, sid)
    assert first not in known
    save_interval(10)
    checkpoint = session_checkpoint(sample_db, sid)
    pending = next_question(sample_db, sid)
    for _ in range(interval - 1):
        assert answer(sample_db, sid) in known
    second = answer(sample_db, sid)
    assert second not in known | {first}
    rollback_session(sample_db, sid, checkpoint)
    assert next_question(sample_db, sid) == pending
    for _ in range(interval - 1):
        assert answer(sample_db, sid) in known
    assert answer(sample_db, sid) == second


def test_miss_spacing_and_completion(sample_db):
    sid = start(sample_db, adaptive=True, recommended_interval=8, mastery_policy=Policy((1,)))
    missed = answer(sample_db, sid, False)
    other = answer(sample_db, sid)
    assert other != missed
    assert answer(sample_db, sid) == missed
    rest = {answer(sample_db, sid) for _ in range(8)}
    assert len(rest | {other, missed}) == 10
    assert next_question(sample_db, sid) is None


def test_conventional_history_is_not_new(sample_db):
    old = start(sample_db, 10)
    known = {answer(sample_db, old) for _ in range(9)}
    sid = start(sample_db, adaptive=True, recommended_interval=8)
    assert answer(sample_db, sid) not in known
    assert {answer(sample_db, sid) for _ in range(9)} == known
    assert next_question(sample_db, sid) is None


@pytest.mark.parametrize("options", [
    dict(adaptive=True, recommended_interval=True),
    dict(adaptive=True, recommended_interval=5),
    dict(adaptive=True, recommended_interval=8, weak=True),
    dict(recommended_interval=8),
    dict(adaptive=True, recommended_interval=8, count=1),
])
def test_reject_invalid_mode_without_session(sample_db, options):
    with pytest.raises(ValueError):
        start(sample_db, **options)
    with closing(connect(sample_db)) as db:
        assert db.execute("SELECT count(*) FROM exam_session").fetchone()[0] == 0
