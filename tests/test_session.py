from contextlib import closing
import pytest
from ham_lme.database import connect, migrate, MIGRATIONS
from ham_lme.engine import select_questions
from ham_lme.session import (create_session, next_question, submit, load_attempts,
                             session_statistics, session_status)

@pytest.fixture
def exam(sample_db):
    questions = select_questions(sample_db, 3, "TGE", synthetic=True, seed=42,
                                 as_of="2026-11-27")
    return sample_db, create_session(sample_db, questions), questions

def correct_input(q):
    return next(d for d,c in zip("ABCD", q.choices) if c[0]==q.correct_choice)+"C"

def test_resume(exam):
    path, sid, questions = exam
    assert next_question(path,sid) == (0,questions[0])
    result = submit(path,sid,0,correct_input(questions[0]),12.5)
    assert next_question(path,sid) == (1,questions[1])
    assert load_attempts(path,sid) == [result]
    assert session_statistics(path,sid)["overall"]["mastery"] == 1
    with closing(connect(path)) as db:
        assert db.execute("SELECT elapsed_seconds FROM attempt").fetchone()[0] == 12.5

def test_completion(exam):
    path,sid,questions = exam
    for i,q in enumerate(questions):
        submit(path,sid,i,correct_input(q),1)
    assert next_question(path,sid) is None
    assert session_status(path,sid) == {"id":sid,"total":3,"answered":3,"completed":True,"name":None,"archived":False}
    with pytest.raises(ValueError):
        submit(path,sid,2,"AC",1)

def test_duplicate(exam):
    path,sid,questions = exam
    submit(path,sid,0,"AC",1)
    with pytest.raises(ValueError):
        submit(path,sid,0,"AC",1)
    assert len(load_attempts(path,sid)) == 1

@pytest.mark.parametrize("position,value,elapsed", [(1,"AC",1),(0,"X",1),(0,"AC",-1),(0,"AC",float("nan"))])
def test_invalid_submission(exam,position,value,elapsed):
    path,sid,questions = exam
    with pytest.raises(ValueError):
        submit(path,sid,position,value,elapsed)
    assert next_question(path,sid) == (0,questions[0])
    assert load_attempts(path,sid) == []

def test_snapshot(exam):
    path,sid,questions = exam
    with closing(connect(path)) as db, db:
        db.execute("UPDATE question SET wording='Changed' WHERE id=?", (questions[0].id,))
    assert next_question(path,sid) == (0,questions[0])

def test_empty_and_repeated_question_session(exam):
    path,sid,questions = exam
    with pytest.raises(ValueError):
        create_session(path,[])
    repeated = create_session(path,[questions[0],questions[0]])
    assert next_question(path,repeated) == (0,questions[0])
    submit(path,repeated,0,correct_input(questions[0]),1)
    assert next_question(path,repeated) == (1,questions[0])
    submit(path,repeated,1,correct_input(questions[0]),1)
    assert len(load_attempts(path,repeated)) == 2
    assert next_question(path,repeated) is None

def test_upgrade(tmp_path):
    path = tmp_path/"old.db"
    with closing(connect(path)) as db:
        db.executescript(MIGRATIONS[0]+"PRAGMA user_version=1;")
        db.execute("INSERT INTO topic(name) VALUES ('preserved')")
        db.commit()
    assert migrate(path) == list(range(2,len(MIGRATIONS)+1))
    with closing(connect(path)) as db:
        assert db.execute("SELECT name FROM topic").fetchone()[0] == "preserved"
