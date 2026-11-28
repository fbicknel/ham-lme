from contextlib import closing
from ham_lme.database import connect
from ham_lme.engine import select_questions
from ham_lme.mastery import Policy
from ham_lme.session import (create_session,next_question,submit,discard_session,
                             load_attempts,mastery_report,latest_unfinished)


def test_interleaved_retained_sessions(sample_db):
    q,filler = select_questions(sample_db,2,"TGE",synthetic=True,seed=42,as_of="2026-11-27")
    def answer(sid,correct=True):
        pos,item=next_question(sample_db,sid)
        letter=next(d for d,c in zip("ABCD",item.choices) if (c[0]==item.correct_choice)==correct)
        return submit(sample_db,sid,pos,letter+"R",1)
    a=create_session(sample_db,[q,filler],adaptive=True,mastery_policy=Policy((1,2)))
    answer(a,False)
    pending=next_question(sample_db,a)
    b=create_session(sample_db,[q],adaptive=True,mastery_policy=Policy((1,2)))
    answer(b)
    assert next_question(sample_db,a)==pending
    discard_session(sample_db,b)
    assert latest_unfinished(sample_db)==a
    assert next_question(sample_db,a)==pending
    assert len(load_attempts(sample_db,a))==1
    for _ in range(5):
        answer(a)
    assert next_question(sample_db,a) is None
    assert mastery_report(sample_db,a)["mastered"]==2
    with closing(connect(sample_db)) as db:
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
