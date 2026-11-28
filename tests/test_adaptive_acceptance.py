import json
from contextlib import closing
from ham_lme.database import connect
from ham_lme.engine import select_questions
from ham_lme.session import (create_session, next_question, submit, mastery_report,
                             latest_unfinished, discard_session)
from ham_lme.export import export_session
from ham_lme.mastery import Policy


def population(path):
    return select_questions(path,2,"TGE",synthetic=True,seed=42,as_of="2026-11-27")


def answer(path,sid,correct=True,confidence="R"):
    pos,q = next_question(path,sid)
    letter = next(d for d,c in zip("ABCD",q.choices) if (c[0]==q.correct_choice)==correct)
    submit(path,sid,pos,letter+confidence,1)
    return q.id


def test_default_backoff_resume_export(sample_db,tmp_path):
    q,filler = population(sample_db)
    sid = create_session(sample_db,[q,filler],adaptive=True)
    positions = []
    for n in range(1,21):
        pending = next_question(sample_db,sid)
        assert pending is not None
        assert latest_unfinished(sample_db)==sid
        assert next_question(sample_db,sid)==pending
        if answer(sample_db,sid,n!=1)==q.id:
            positions.append(n)
    assert positions==[1,3,6,11,20]
    assert next_question(sample_db,sid) is None
    report = mastery_report(sample_db,sid)
    assert report["mastered"]==2
    assert report["presentations"]==20
    data=json.loads(export_session(sample_db,sid,tmp_path/"exam.json").read_text())
    assert data["mastery"]==report
    assert len(data["questions"])==20
    discard_session(sample_db,sid)
    with closing(connect(sample_db)) as db:
        assert db.execute("SELECT count(*) FROM question_mastery").fetchone()[0]==0
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_external_filler_regression(sample_db):
    q,filler=population(sample_db)
    prior=create_session(sample_db,[filler])
    answer(sample_db,prior)
    sid=create_session(sample_db,[q],adaptive=True,wider=[filler],mastery_policy=Policy((1,)))
    assert answer(sample_db,sid,False)==q.id
    assert answer(sample_db,sid,False)==filler.id
    assert answer(sample_db,sid)==q.id
    assert answer(sample_db,sid)==filler.id
    assert next_question(sample_db,sid) is None
    report=mastery_report(sample_db,sid)
    assert report["mastered"]==report["population"]==1
    assert report["external"]["mastered"]==1


def test_unlimited_beyond_default_budget(sample_db):
    q,filler=population(sample_db)
    sid=create_session(sample_db,[q,filler],adaptive=True,mastery_policy=Policy((1,),None))
    for correct in (False,True,False,True,False,True,True):
        answer(sample_db,sid,correct)
    assert next_question(sample_db,sid) is None
    assert mastery_report(sample_db,sid)["outcome"]=="mastered"


def test_completed_report_stable_after_discard(sample_db,tmp_path):
    q,filler=population(sample_db)
    first=create_session(sample_db,[q])
    answer(sample_db,first,False)
    sid=create_session(sample_db,[q],adaptive=True,mastery_policy=Policy((1,2)))
    answer(sample_db,sid)
    before=mastery_report(sample_db,sid)
    assert before["outcome"]=="spacing_blocked"
    assert before["reinforcing"]==1
    discard_session(sample_db,first)
    assert mastery_report(sample_db,sid)==before
    data=json.loads(export_session(sample_db,sid,tmp_path/"stable.json").read_text())
    assert data["mastery"]==before


def test_question_feedback(sample_db):
    from ham_lme.session import question_feedback
    from ham_lme.tui import feedback_lines
    q,filler = population(sample_db)
    sid = create_session(sample_db,[q,filler],adaptive=True,mastery_policy=Policy((1,2)))
    assert question_feedback(sample_db,sid,0)["status"] == "unseen"
    answer(sample_db,sid,False)
    info = question_feedback(sample_db,sid,0,answered=True)
    assert info["prior"] == ("unseen",0)
    assert info["interval"] == 1
    assert info["incorrect"] == info["presentations"] == 1
    answer(sample_db,sid)
    assert question_feedback(sample_db,sid,2)["status"] == "reinforcing"
    answer(sample_db,sid)
    info = question_feedback(sample_db,sid,2,answered=True)
    assert info["prior"] == ("reinforcing",0)
    assert info["level"] == 1
    assert info["interval"] == 2
    assert info["presentations"] == 2
    assert "Reinforcing 0/2 -> Reinforcing 1/2" in feedback_lines(info,answered=True)[0]
