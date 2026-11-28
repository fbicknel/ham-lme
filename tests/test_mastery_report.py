from ham_lme.engine import select_questions
from ham_lme.session import create_session, mastery_report, next_question, submit
from ham_lme.tui import mastery_lines


def test_report(sample_db):
    questions = select_questions(sample_db, 1, "TGE", synthetic=True, seed=42,
                                 as_of="2026-11-27")
    sid = create_session(sample_db, questions, adaptive=True)
    assert mastery_report(sample_db,sid)["population"] == 1
    pos,q = next_question(sample_db,sid)
    value = next(d for d,c in zip("ABCD",q.choices) if c[0] == q.correct_choice)+"R"
    submit(sample_db,sid,pos,value,1)
    report = mastery_report(sample_db,sid)
    assert report["mastered"] == report["qualifying"] == report["presentations"] == 1
    assert report["outcome"] == "mastered"
    assert report["outstanding"] == []
    assert report["revocations"] == 0
    assert "Mastery achieved" in mastery_lines(report)


def test_survey_report(sample_db):
    questions = select_questions(sample_db, 1, "TGE", synthetic=True, seed=42,
                                 as_of="2026-11-27")
    sid = create_session(sample_db,questions)
    assert mastery_report(sample_db,sid) is None
    assert mastery_lines(None) == []
