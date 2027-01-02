from contextlib import closing
import pytest
from ham_lme.database import connect
from ham_lme.engine import select_questions
from ham_lme.mastery import Policy, Status
from ham_lme.mastery_store import current_state
from ham_lme.session import create_session, submit, discard_session, load_attempts


def answer(q, correct=True):
    return next(d for d,c in zip("ABCD", q.choices)
                if (c[0] == q.correct_choice) == correct) + "R"


def test_persistence(sample_db):
    q, filler = select_questions(sample_db, 2, "TGE", synthetic=True, seed=42,
                                 as_of="2026-11-27")
    sid = create_session(sample_db, [q, filler, q], mastery_policy=Policy((1,)))
    submit(sample_db, sid, 0, answer(q, False), 1)
    with closing(connect(sample_db)) as db:
        state = current_state(db, sid, q.id)
        assert state.status == Status.REINFORCING
        assert state.due == 3
    submit(sample_db, sid, 1, answer(filler), 1)
    submit(sample_db, sid, 2, answer(q), 1)
    with closing(connect(sample_db)) as db:
        assert current_state(db, sid, q.id).status == Status.MASTERED
    discard_session(sample_db, sid)
    with closing(connect(sample_db)) as db:
        assert db.execute("SELECT count(*) FROM question_mastery").fetchone()[0] == 0


def test_early_attempt_rolls_back(sample_db):
    q = select_questions(sample_db, 1, "TGE", synthetic=True, seed=42,
                         as_of="2026-11-27")[0]
    sid = create_session(sample_db, [q,q], mastery_policy=Policy())
    submit(sample_db, sid, 0, answer(q, False), 1)
    with pytest.raises(ValueError, match="not yet due"):
        submit(sample_db, sid, 1, answer(q), 1)
    assert len(load_attempts(sample_db, sid)) == 1


def test_discard_preserves_other_evidence(sample_db):
    q = select_questions(sample_db, 1, "TGE", synthetic=True, seed=42,
                         as_of="2026-11-27")[0]
    first = create_session(sample_db, [q])
    submit(sample_db, first, 0, answer(q), 1)
    second = create_session(sample_db, [q])
    submit(sample_db, second, 0, answer(q, False), 1)
    discard_session(sample_db, second)
    with closing(connect(sample_db)) as db:
        assert current_state(db, first, q.id).status == Status.MASTERED


def test_meter_tracks_recovery_and_discard(sample_db):
    from ham_lme.learn_o_meter import MeterCounts, stored_meter

    q, filler = select_questions(sample_db, 2, "TGE", synthetic=True, seed=42,
                                 as_of="2026-11-27")
    sid = create_session(sample_db, [q, filler, q], mastery_policy=Policy((1,)))
    with closing(connect(sample_db)) as db:
        db.execute("PRAGMA query_only=ON")
        scope = [q.id, q.id, filler.id]
        assert stored_meter(db, scope, 1) == MeterCounts(0, 0, 0, 2)
        submit(sample_db, sid, 0, answer(q, False), 1)
        assert stored_meter(db, scope, 1) == MeterCounts(1, 0, 0, 1)
        submit(sample_db, sid, 1, answer(filler), 1)
        submit(sample_db, sid, 2, answer(q), 1)
        assert current_state(db, sid, q.id).status == Status.MASTERED
        assert stored_meter(db, scope, 1) == MeterCounts(1, 0, 1, 0)
        later = []
        for extra in range(1, 4):
            later.append(create_session(sample_db, [q]))
            submit(sample_db, later[-1], 0, answer(q), 1)
            assert stored_meter(db, [q.id], 1).green == int(extra == 3)
        for other in reversed(later):
            discard_session(sample_db, other)
        assert stored_meter(db, [q.id], 1).red == 1
        discard_session(sample_db, sid)
        assert stored_meter(db, scope, 1) == MeterCounts(0, 0, 0, 2)


def test_meter_correct_guess_is_not_a_miss_or_mastery(sample_db):
    from ham_lme.learn_o_meter import MeterCounts, stored_meter

    q, = select_questions(sample_db, 1, "TGE", synthetic=True, seed=42,
                          as_of="2026-11-27")
    with closing(connect(sample_db)) as db:
        for n in range(3):
            sid = create_session(sample_db, [q])
            submit(sample_db, sid, 0, answer(q)[0] + "G", 1)
            expected = MeterCounts(0, 0, 1, 0) if n < 2 else MeterCounts(1, 0, 0, 0)
            assert stored_meter(db, [q.id], 1) == expected
