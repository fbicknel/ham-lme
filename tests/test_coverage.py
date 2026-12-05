from ham_lme.coverage import coverage_report
from ham_lme.engine import select_questions
from ham_lme.session import create_session, next_question, submit


def test_coverage_requires_answer(sample_db):
    before = coverage_report(sample_db,("T",),synthetic=True)
    assert before["population"] > 1
    assert before["answered"] == 0
    questions = select_questions(sample_db,2,("T",),synthetic=True)
    sid = create_session(sample_db,questions)
    assert coverage_report(sample_db,("T",),synthetic=True) == before
    position,q = next_question(sample_db,sid)
    submit(sample_db,sid,position,"AG",1.0)
    after = coverage_report(sample_db,("T",),synthetic=True)
    assert after["answered"] == 1
    assert after["unseen"] == before["population"]-1
    assert after["classes"]["T"]["answered"] == 1


def test_empty_official_coverage(sample_db):
    report = coverage_report(sample_db)
    assert report["population"] == 0
    assert report["coverage"] is None
