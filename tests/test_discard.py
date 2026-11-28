import pytest
from ham_lme.engine import select_questions
from ham_lme.session import create_session, submit, discard_session, latest_unfinished, session_status, next_question

def test_discard_isolated(sample_db):
    qs = select_questions(sample_db, 3, "TGE", synthetic=True, seed=42, as_of="2026-11-27")
    first = create_session(sample_db, qs)
    second = create_session(sample_db, qs)
    submit(sample_db, second, 0, "AC", 1)
    assert latest_unfinished(sample_db) == second
    discard_session(sample_db, second)
    with pytest.raises(ValueError, match="Unknown session"):
        session_status(sample_db, second)
    assert latest_unfinished(sample_db) == first
    assert next_question(sample_db, first) == (0, qs[0])
    discard_session(sample_db, first)
    with pytest.raises(ValueError, match="No unfinished"):
        latest_unfinished(sample_db)
