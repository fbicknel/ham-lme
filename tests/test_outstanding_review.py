from contextlib import closing
import pytest
from ham_lme.database import connect
from ham_lme.engine import select_questions
from ham_lme.session import create_session, next_question, submit, review_session, mastery_report

def answer(q, correct=True):
    return next(d for d,c in zip("ABCD", q.choices) if (c[0] == q.correct_choice) == correct) + "C"

def test_outstanding_review(sample_db):
    questions = select_questions(sample_db, 3, "TGE", synthetic=True, seed=42, as_of="2026-11-27")
    source = create_session(sample_db, questions)
    for i,q in enumerate(questions):
        submit(sample_db, source, i, answer(q, i != 0), 1)
    sid = review_session(sample_db, source, outstanding=True)
    assert mastery_report(sample_db, sid)["population"] == 1
    assert next_question(sample_db, sid)[1].id == questions[0].id
    with closing(connect(sample_db)) as db:
        assert db.execute("SELECT count(*) FROM adaptive_candidate WHERE session_id=? AND initial=0", (sid,)).fetchone()[0] == 2
    while (pending := next_question(sample_db, sid)) is not None:
        pos,q = pending
        submit(sample_db, sid, pos, answer(q), 1)
    assert mastery_report(sample_db, sid)["mastered"] == 1
    with pytest.raises(ValueError, match="No outstanding"):
        review_session(sample_db, source, outstanding=True)
    with closing(connect(sample_db)) as db:
        assert db.execute("SELECT count(*) FROM attempt WHERE session_id=?", (source,)).fetchone()[0] == 3
        assert db.execute("SELECT count(*) FROM exam_session").fetchone()[0] == 2
