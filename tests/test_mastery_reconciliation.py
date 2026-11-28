from contextlib import closing
from ham_lme.database import connect
from ham_lme.engine import select_questions
from ham_lme.mastery import Policy
from ham_lme.session import create_session, next_question, submit, discard_session


def test_discard_prerequisite(sample_db):
    q, filler = select_questions(sample_db,2,"TGE",synthetic=True,seed=42,as_of="2026-11-27")
    def respond(sid, correct):
        pos, question = next_question(sample_db,sid)
        value = next(d for d,c in zip("ABCD",question.choices)
                     if (c[0]==question.correct_choice)==correct)+"R"
        submit(sample_db,sid,pos,value,1)
    first = create_session(sample_db,[q])
    respond(first,False)
    second = create_session(sample_db,[q],mastery_policy=Policy((1,2)))
    respond(second,True)
    with closing(connect(sample_db)) as db:
        assert tuple(db.execute("SELECT status,level FROM question_mastery WHERE question_id=?",(q.id,)).fetchone()) == ("reinforcing",1)
    discard_session(sample_db,first)
    with closing(connect(sample_db)) as db:
        assert tuple(db.execute("SELECT status,level FROM question_mastery WHERE question_id=?",(q.id,)).fetchone()) == ("mastered",2)
        assert db.execute("SELECT count(*) FROM attempt WHERE session_id=?",(second,)).fetchone()[0] == 1
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
