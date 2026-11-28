from contextlib import closing
from ham_lme.database import connect
from ham_lme.engine import select_questions
from ham_lme.mastery import Policy
from ham_lme.session import create_session, next_question, submit, discard_session


def questions(path):
    return select_questions(path, 2, "TGE", synthetic=True, seed=42,
                            as_of="2026-11-27")


def respond(path, sid, correct=True):
    pos, q = next_question(path, sid)
    value = next(d for d,c in zip("ABCD", q.choices)
                 if (c[0] == q.correct_choice) == correct) + "R"
    submit(path, sid, pos, value, 1)
    return q.id


def outcome(path, sid):
    with closing(connect(path)) as db:
        return db.execute("SELECT outcome FROM adaptive_exam WHERE session_id=?", (sid,)).fetchone()[0]


def test_spacing(sample_db):
    q, filler = questions(sample_db)
    sid = create_session(sample_db, [q,filler], adaptive=True, mastery_policy=Policy((1,2)))
    assert respond(sample_db,sid,False) == q.id
    assert respond(sample_db,sid) == filler.id
    assert respond(sample_db,sid) == q.id
    assert respond(sample_db,sid) == filler.id
    assert respond(sample_db,sid) == filler.id
    assert respond(sample_db,sid) == q.id
    assert next_question(sample_db,sid) is None
    assert outcome(sample_db,sid) == "mastered"
    discard_session(sample_db,sid)


def test_spacing_blocked(sample_db):
    q = questions(sample_db)[0]
    sid = create_session(sample_db,[q],adaptive=True,mastery_policy=Policy(max_cycles=None))
    respond(sample_db,sid,False)
    assert next_question(sample_db,sid) is None
    assert outcome(sample_db,sid) == "spacing_blocked"


def test_exhaustion(sample_db):
    q,filler = questions(sample_db)
    sid = create_session(sample_db,[q,filler],adaptive=True,mastery_policy=Policy((1,),2))
    for correct in (False,True,False,True,False):
        respond(sample_db,sid,correct)
    assert next_question(sample_db,sid) is None
    assert outcome(sample_db,sid) == "cycle_exhausted"


def test_snapshot_and_unsafe_order(sample_db):
    q = questions(sample_db)[0]
    with closing(connect(sample_db)) as db, db:
        db.execute("UPDATE question SET shuffle_safe=0 WHERE id=?", (q.id,))
    sid = create_session(sample_db,[q],adaptive=True)
    first = next_question(sample_db,sid)
    assert first == next_question(sample_db,sid)
    assert [c[0] for c in first[1].choices] == list("ABCD")
