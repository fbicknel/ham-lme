from contextlib import closing
from datetime import datetime, timezone

from ham_lme.database import connect
from ham_lme.engine import select_questions
from ham_lme.session import create_session, submit
from ham_lme.retention_selection import due_reviews


def test_due_review_selection(sample_db):
    q = select_questions(sample_db, 1, "T", synthetic=True, seed=1)[0]
    sid = create_session(sample_db, [q], adaptive=True)
    correct = next(d for d, c in zip("ABCD", q.choices) if c[0] == q.correct_choice)
    submit(sample_db, sid, 0, correct + "C", 5)
    with closing(connect(sample_db)) as db, db:
        db.execute("UPDATE attempt SET answered_at='2026-01-01 00:00:00'")
        early = datetime(2026, 1, 2, tzinfo=timezone.utc)
        due = datetime(2026, 1, 3, tzinfo=timezone.utc)
        assert due_reviews(db, [q.id], early) == {}
        assert due_reviews(db, [q.id], due) == {q.id: due}
    chosen = select_questions(sample_db, 1, "T", synthetic=True,
                              outstanding_percent=100, retention_at=due)
    assert chosen[0].id == q.id
