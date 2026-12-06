from ham_lme.coverage import coverage_report
from ham_lme.engine import select_questions
from ham_lme.session import create_session, next_question, submit


def test_coverage_requires_answer(sample_db):
    before = coverage_report(sample_db,("T",),synthetic=True)
    assert before["population"] > 1
    assert before["answered"] == 0
    questions = select_questions(sample_db,2,("T",),synthetic=True)
    sid = create_session(sample_db,questions)
    allocated = coverage_report(sample_db,("T",),synthetic=True)
    assert allocated["answered"] == 0
    assert allocated["allocated"] == 2
    assert allocated["unexammed"] == before["population"]-2
    position,q = next_question(sample_db,sid)
    submit(sample_db,sid,position,"AG",1.0)
    after = coverage_report(sample_db,("T",),synthetic=True)
    assert after["answered"] == 1
    assert after["allocated"] == 2
    assert after["unseen"] == before["population"]-1
    assert after["classes"]["T"]["answered"] == 1


def test_empty_official_coverage(sample_db):
    report = coverage_report(sample_db)
    assert report["population"] == 0
    assert report["coverage"] is None


def test_adaptive_wider_not_allocated(sample_db):
    population = select_questions(sample_db,None,("T",),synthetic=True)
    create_session(sample_db,population[:2],adaptive=True,wider=population)
    report = coverage_report(sample_db,("T",),synthetic=True)
    assert report["allocated"] == 2
    assert report["answered"] == 0
    assert report["unexammed"] == len(population)-2
    assert sum(q["allocated"] for q in report["questions"]) == 2
