from contextlib import closing
from datetime import datetime, timezone

from ham_lme.database import connect
from ham_lme.engine import select_questions
from ham_lme.retention import history
from ham_lme.session import create_session, submit


def test_history_exact_revision_and_retained_order(sample_db):
    q = select_questions(sample_db, 1, "T", synthetic=True, seed=1)[0]
    first = create_session(sample_db, [q])
    second = create_session(sample_db, [q])
    correct = next(d for d, c in zip("ABCD", q.choices) if c[0] == q.correct_choice)
    submit(sample_db, second, 0, correct + "C", 5)
    submit(sample_db, first, 0, correct + "G", 120, timing_quality="interrupted")
    with closing(connect(sample_db)) as db, db:
        db.execute("UPDATE attempt SET answered_at='2026-01-01 12:00:00'")
        rows = history(db, q.id)
        assert [e.session_id for e in rows] == [second, first]
        assert rows[0].answered_at == datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
        assert rows[0].qualifies and not rows[1].qualifies
        assert rows[1].timing_quality == "interrupted"
        assert rows[0].mastery_status is None
        other = db.execute("SELECT id FROM question WHERE id != ? LIMIT 1", (q.id,)).fetchone()[0]
        assert history(db, other) == ()
        db.execute("DELETE FROM attempt WHERE session_id=?", (second,))
        assert history(db, q.id) == (rows[1],)
