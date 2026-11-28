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
