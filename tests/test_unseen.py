import pytest
from ham_lme.engine import select_questions, NoEligibleQuestions
from ham_lme.session import create_session, next_question, submit
from ham_lme.coverage import coverage_report


def test_unseen_exhaustion(sample_db):
    seen = set()
    total = coverage_report(sample_db,("T",),synthetic=True)["population"]
    while len(seen) < total:
        questions = select_questions(sample_db,3,("T",),synthetic=True,unseen=True)
        assert len(questions) == min(3,total-len(seen))
        assert not seen.intersection(q.id for q in questions)
        sid = create_session(sample_db,questions)
        while (current := next_question(sample_db,sid)) is not None:
            position,q = current
            submit(sample_db,sid,position,"AG",1.0)
            seen.add(q.id)
    with pytest.raises(NoEligibleQuestions,match="No unseen"):
        select_questions(sample_db,3,("T",),synthetic=True,unseen=True)
    assert coverage_report(sample_db,("T",),synthetic=True)["coverage"] == 1


def test_unseen_unanswered_allocations_excluded(sample_db):
    questions = select_questions(sample_db,None,("T",),synthetic=True,unseen=True)
    create_session(sample_db,questions[:1])
    again = select_questions(sample_db,None,("T",),synthetic=True,unseen=True)
    assert {q.id for q in questions[1:]} == {q.id for q in again}
    assert coverage_report(sample_db,('T',),synthetic=True)['answered'] == 0


def test_unseen_conflicting_focus(sample_db):
    with pytest.raises(ValueError,match="Unseen selection"):
        select_questions(sample_db,3,("T",),synthetic=True,unseen=True,weak=True)
