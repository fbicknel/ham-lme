import json
from ham_lme.engine import select_questions
from ham_lme.session import create_session, next_question, submit, mastery_report
from ham_lme.export import export_session


def test_entry_and_exit(sample_db,tmp_path):
    q, other = select_questions(sample_db,2,"TGE",synthetic=True,seed=42,as_of="2026-11-27")
    def respond(sid):
        pos,question = next_question(sample_db,sid)
        value = next(d for d,c in zip("ABCD",question.choices) if c[0]==question.correct_choice)+"R"
        submit(sample_db,sid,pos,value,1)
    first = create_session(sample_db,[q])
    respond(first)
    sid = create_session(sample_db,[q,other],adaptive=True)
    assert mastery_report(sample_db,sid)["mastered_at_entry"] == 1
    while next_question(sample_db,sid) is not None:
        respond(sid)
    report = mastery_report(sample_db,sid)
    assert report["mastered"] == 2
    assert report["newly_mastered"] == 1
    assert report["regressed"] == 0
    target = export_session(sample_db,sid,tmp_path/"report.json")
    assert json.loads(target.read_text())["mastery"] == report


def test_unknown_legacy_baseline(sample_db):
    from contextlib import closing
    from ham_lme.database import connect
    q = select_questions(sample_db,1,"TGE",synthetic=True,seed=42,as_of="2026-11-27")[0]
    sid = create_session(sample_db,[q],adaptive=True)
    with closing(connect(sample_db)) as db, db:
        db.execute("UPDATE adaptive_candidate SET entry_status=NULL WHERE session_id=?",(sid,))
    assert mastery_report(sample_db,sid)["mastered_at_entry"] is None
