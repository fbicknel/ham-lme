from contextlib import closing
import pytest
from ham_lme.database import connect
from ham_lme.engine import select_questions
from ham_lme.session import (create_session, review_session, next_question, submit,
                             load_attempts, list_sessions, discard_session, mastery_report)


def test_review_lineage(sample_db):
    qs = select_questions(sample_db, 2, "TGE", synthetic=True, seed=42, as_of="2026-11-27")
    source = create_session(sample_db, qs, adaptive=True)
    with pytest.raises(ValueError, match="completed"):
        review_session(sample_db, source)
    while (pending := next_question(sample_db, source)):
        pos, q = pending
        answer = next(d for d,c in zip("ABCD",q.choices) if c[0] == q.correct_choice)
        submit(sample_db, source, pos, answer+"C", 1)
    before = load_attempts(sample_db, source)
    sid = review_session(sample_db)
    assert sid != source
    assert list_sessions(sample_db)[0]["source_session_id"] == source
    assert mastery_report(sample_db,sid)["mastered_at_entry"] == 2
    with closing(connect(sample_db)) as db:
        assert {r[0] for r in db.execute("SELECT question_id FROM adaptive_candidate WHERE session_id=? AND initial=1",(sid,))} == {q.id for q in qs}
    assert load_attempts(sample_db,source) == before
    discard_session(sample_db,sid)
    assert load_attempts(sample_db,source) == before
