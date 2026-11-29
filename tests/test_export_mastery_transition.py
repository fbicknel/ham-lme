import json
from ham_lme.engine import select_questions
from ham_lme.session import create_session, next_question, submit
from ham_lme.export import export_session

def test_export_mastery_transition(sample_db, tmp_path):
    questions = select_questions(sample_db, 3, "TGE", synthetic=True, as_of="2026-11-27")
    sid = create_session(sample_db, questions, adaptive=True)
    pos,q = next_question(sample_db,sid)
    wrong = next(d for d,c in zip("ABCD",q.choices) if c[0] != q.correct_choice)
    submit(sample_db,sid,pos,wrong+"C",1)
    data = json.loads(export_session(sample_db,sid,tmp_path/"export.json").read_text())
    assert data["questions"][0]["mastery_transition"] == {
        "prior_status":"unseen","prior_level":0,"status":"reinforcing","level":0,
        "failed_cycles":0,"due_position":3,"intervening_questions":1}
    assert data["questions"][1]["mastery_transition"] is None
