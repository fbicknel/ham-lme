from datetime import datetime, timezone
from contextlib import closing
import pytest

from ham_lme.database import connect
from ham_lme.engine import select_questions
from ham_lme.session import create_session, next_question, submit, review_session, list_sessions
from ham_lme.retention_selection import NoEligibleQuestions

AT = datetime(2026, 1, 4, tzinfo=timezone.utc)


def select(db, **kwargs):
    return select_questions(db, 10, "T", synthetic=True, retention_at=AT, **kwargs)


@pytest.mark.parametrize("flags", [{"weak": True}, {"due": True}, {"weak": True, "due": True}])
def test_empty_focus(sample_db, flags):
    with pytest.raises(NoEligibleQuestions):
        select(sample_db, **flags)


def test_due_focus_and_review(sample_db):
    q = select_questions(sample_db, 1, "T", synthetic=True, seed=1)[0]
    sid = create_session(sample_db, [q], adaptive=True)
    position, presented = next_question(sample_db, sid)
    answer = next(d for d, c in zip("ABCD", presented.choices)
                  if c[0] == presented.correct_choice)
    assert submit(sample_db, sid, position, answer + "C", 5).correct
    with closing(connect(sample_db)) as db, db:
        db.execute("UPDATE attempt SET answered_at='2026-01-01 00:00:00'")
    assert [x.id for x in select(sample_db, due=True)] == [q.id]
    assert [x.id for x in select(sample_db, weak=True, due=True)] == [q.id]
    with pytest.raises(NoEligibleQuestions):
        select(sample_db, weak=True)
    review = review_session(sample_db, sid, due=True, retention_at=AT)
    assert next_question(sample_db, review)[1].id == q.id
    assert next(r for r in list_sessions(sample_db) if r["id"] == review)["source_session_id"] == sid
    with pytest.raises(NoEligibleQuestions):
        review_session(sample_db, sid, weak=True, retention_at=AT)


def test_mixed_focus_distinct_and_weighted(sample_db):
    from ham_lme.retention_selection import selection_weights
    questions = select_questions(sample_db, 3, "T", synthetic=True, seed=42)
    mastered, weak, regular = questions
    for q, correct in ((mastered, True), (weak, False)):
        sid = create_session(sample_db, [q], adaptive=True)
        position, presented = next_question(sample_db, sid)
        answer = next(d for d, c in zip("ABCD", presented.choices)
                      if (c[0] == presented.correct_choice) == correct)
        submit(sample_db, sid, position, answer + "C", 5)
    with closing(connect(sample_db)) as db, db:
        db.execute("UPDATE attempt SET answered_at='2026-01-01 00:00:00'")
        weights = selection_weights(db, [q.id for q in questions], AT)
        assert weights[mastered.id] == 4.5
        assert weights[weak.id] == 2
        assert weights[regular.id] == 1
    selected = select(sample_db, weak=True, due=True, seed=42)
    assert {q.id for q in selected} == {mastered.id, weak.id}
    assert selected == select(sample_db, weak=True, due=True, seed=42)


def test_completion_retention_breakdown(sample_db):
    from ham_lme.session import mastery_report
    q = select_questions(sample_db, 1, "T", synthetic=True, seed=1)[0]
    sid = create_session(sample_db, [q], adaptive=True)
    position, presented = next_question(sample_db, sid)
    answer = next(d for d, c in zip("ABCD", presented.choices)
                  if c[0] == presented.correct_choice)
    submit(sample_db, sid, position, answer + "C", 5)
    report = mastery_report(sample_db, sid)
    assert report["mastered_due"] == 0
    assert report["mastered_not_due"] == 1
    assert sum(report[k] for k in ("unseen", "reinforcing", "deferred",
                                   "mastered_due", "mastered_not_due")) == report["population"]
