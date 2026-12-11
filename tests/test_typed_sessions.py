"""Typed session/attempt persistence uses the common learner evidence ledger."""
from contextlib import closing
from dataclasses import replace
import json
import sqlite3

import pytest

from ham_lme import database, program_scope
from ham_lme.answer_formats import ChoiceResponse, SINGLE_CHOICE, MULTIPLE_SELECTION
from ham_lme.engine import Attempt, select_questions
from ham_lme.export import export_session
from ham_lme.pool_ingest import Assignment, ChoiceQuestionRecord, QuestionRecord, SourceRevision, install_revision
from ham_lme.question_presentation import SessionChoice, TypedAttempt
from ham_lme.retention import history
from ham_lme.scoped_learning import create_scoped_session
from ham_lme.session import (create_session, next_question, submit, submit_choice, load_attempts,
    session_status, session_statistics, mastery_report, retake_session, review_session,
    session_checkpoint, rollback_session, discard_session)
from ham_lme.session_scope import examination_scope
from ham_lme.synthetic import seed

DAY = "2026-12-10"
TRUE = ChoiceQuestionRecord("true","1","True?",(("yes","Yes"),("no","No")),
    SINGLE_CHOICE,("yes",),"p1",True)
MULTI = ChoiceQuestionRecord("multi","1","Choose all",(("z","Z"),("b","B"),("a","A"),("x","X"),("y","Y")),
    MULTIPLE_SELECTION,("z","a"),"p2",False)
OLD = QuestionRecord("old","1","Legacy?",tuple((c,c) for c in "ABCD"),"B","p3")
SOURCE = SourceRevision("typed","1","fixture",(TRUE,MULTI,OLD),effective_from="2026-01-01")


@pytest.fixture
def scoped(sample_db):
    program_scope.create_program(sample_db,"security","Security",(("A","Alpha"),("B","Beta")),multi_qualification=True)
    install_revision(sample_db,SOURCE,b"original",assignments=(Assignment("security","A"),Assignment("security","B")))
    program_scope.select_program(sample_db,"security")
    return sample_db


def response(q):
    correct = q.key.correct_ids if isinstance(q,SessionChoice) else (q.correct_choice,)
    return ChoiceResponse(tuple(i for i,c in enumerate(q.choices,1) if c[0] in correct))


def answer(path,sid,confidence="C"):
    pos,q=next_question(path,sid)
    return submit_choice(path,sid,pos,response(q),confidence,1.25)


def snapshot(path,table):
    with closing(database.connect(path)) as db:
        return [tuple(r) for r in db.execute("SELECT rowid,* FROM "+table+" ORDER BY rowid")]


@pytest.mark.parametrize("adaptive",[False,True])
def test_mixed_learning_persists_all_formats(scoped,adaptive):
    sid=create_scoped_session(scoped,None,("B","A"),as_of=DAY,seed=7,adaptive=adaptive)
    results=[]
    while next_question(scoped,sid):
        results.append(answer(scoped,sid))
        assert len(results)<=3
    assert len(results)==3 and all(a.correct for a in results)
    assert sum(isinstance(a,TypedAttempt) for a in results)==2
    assert sum(isinstance(a,Attempt) for a in results)==1
    assert load_attempts(scoped,sid)==results
    assert session_status(scoped,sid)["completed"]
    stats=session_statistics(scoped,sid)
    assert stats["overall"]["correct"]==3
    assert stats["classes"]["A"]==stats["classes"]["B"]==stats["overall"]
    with closing(database.connect(scoped)) as db:
        for a in results:
            ev=history(db,a.question.id)
            assert len(ev)==1 and ev[0].correct and ev[0].qualifies
            assert db.execute("SELECT status FROM question_mastery WHERE question_id=?",(a.question.id,)).fetchone()[0]=="mastered"
        assert db.execute("SELECT count(*) FROM typed_attempt").fetchone()[0]==2
        assert db.execute("SELECT count(*) FROM attempt WHERE displayed_choice IS NULL AND original_choice IS NULL").fetchone()[0]==2
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    if adaptive:
        assert mastery_report(scoped,sid)["mastered"]==3


def test_multi_display_order_is_frozen_and_wrong_set_is_evidence(scoped):
    sid=create_scoped_session(scoped,None,("A",),as_of=DAY,shuffle_questions=False,adaptive=True)
    while (pending:=next_question(scoped,sid)) and pending[1].official_id!="multi":
        answer(scoped,sid)
    pos,q=pending
    assert q.choices==MULTI.choices
    assert next_question(scoped,sid)==pending
    result=submit_choice(scoped,sid,pos,ChoiceResponse((1,)),"R",2)
    assert not result.correct and result.original_ids==("z",)
    assert load_attempts(scoped,sid)[-1]==result
    with closing(database.connect(scoped)) as db:
        assert history(db,q.id)[-1].correct is False
        assert db.execute("SELECT status FROM question_mastery WHERE question_id=?",(q.id,)).fetchone()[0]=="reinforcing"


@pytest.mark.parametrize("bad",["legacy","position","duplicate","confidence","stale"])
def test_invalid_submission_is_atomic(scoped,bad):
    sid=create_scoped_session(scoped,None,("A",),as_of=DAY,shuffle_questions=False)
    pos,q=next_question(scoped,sid)
    assert isinstance(q,SessionChoice)
    before=session_checkpoint(scoped,sid)
    with pytest.raises(ValueError):
        if bad=="legacy":
            submit(scoped,sid,pos,"AC",1)
        elif bad=="duplicate":
            submit_choice(scoped,sid,pos,ChoiceResponse((1,1)),"C",1)
        else:
            submit_choice(scoped,sid,pos+int(bad=="stale"),
                          ChoiceResponse((999,)) if bad=="position" else response(q),
                          "X" if bad=="confidence" else "C",1)
    assert session_checkpoint(scoped,sid)==before
    assert load_attempts(scoped,sid)==[]
    assert snapshot(scoped,"typed_attempt")==[]


@pytest.mark.parametrize("adaptive",[False,True])
def test_scope_and_exact_revision_survive_review_retake(scoped,adaptive):
    sid=create_scoped_session(scoped,None,("A","B"),as_of=DAY,seed=3,adaptive=adaptive)
    while next_question(scoped,sid):
        answer(scoped,sid)
    prior=load_attempts(scoped,sid)
    old_ids={a.question.id for a in prior}
    new=replace(MULTI,source_revision="2",correct_ids=("b",))
    install_revision(scoped,replace(SOURCE,revision="2",questions=(TRUE,new,OLD),effective_from="2026-12-11"),b"new")
    program_scope.set_multi_qualification(scoped,"security",False)
    program_scope.select_program(scoped,"amateur-radio")
    for target in (retake_session(scoped,sid),review_session(scoped,sid)):
        assert examination_scope(scoped,target)==examination_scope(scoped,sid)
        while next_question(scoped,target):
            assert answer(scoped,target).question.id in old_ids
        assert {a.question.id for a in load_attempts(scoped,target)}==old_ids


def test_rollback_and_discard_remove_typed_evidence(scoped):
    sid=create_scoped_session(scoped,None,("A",),as_of=DAY,shuffle_questions=False,adaptive=True)
    checkpoint=session_checkpoint(scoped,sid)
    pending=next_question(scoped,sid)
    a=answer(scoped,sid)
    assert isinstance(a,TypedAttempt)
    rollback_session(scoped,sid,checkpoint)
    assert next_question(scoped,sid)==pending
    assert not load_attempts(scoped,sid)
    assert snapshot(scoped,"typed_attempt")==[]
    with closing(database.connect(scoped)) as db:
        assert not history(db,a.question.id)
    answer(scoped,sid)
    discard_session(scoped,sid)
    assert snapshot(scoped,"typed_attempt")==[]
    with closing(database.connect(scoped)) as db:
        assert not history(db,a.question.id)
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_export_typed_and_legacy_answers(scoped,tmp_path):
    sid=create_scoped_session(scoped,None,("A","B"),as_of=DAY)
    while next_question(scoped,sid):
        answer(scoped,sid)
    data=json.loads(export_session(scoped,sid,tmp_path/"typed.json").read_text())
    assert data["version"]==2 and data["scope"]==examination_scope(scoped,sid)
    assert data["statistics"]==session_statistics(scoped,sid)
    for q in data["questions"]:
        if "key" in q:
            assert q["attempt"]["displayed_positions"]==q["correct_displayed_positions"]
            assert set(q["attempt"]["original_ids"])==set(q["key"]["correct_ids"])
            assert "original_choice" not in q["attempt"]
        else:
            assert q["attempt"]["displayed_choice"]==q["correct_displayed_choice"]


def test_legacy_submit_choice_preserves_attempt_shape(sample_db):
    sid=create_session(sample_db,select_questions(sample_db,1,"T",synthetic=True,as_of=DAY))
    a=answer(sample_db,sid)
    assert isinstance(a,Attempt) and a.correct
    assert load_attempts(sample_db,sid)==[a]
    assert snapshot(sample_db,"typed_attempt")==[]


def test_migration_27_to_28_preserves_attempt_rowids_and_history(tmp_path,monkeypatch):
    path=tmp_path/"old.db"
    monkeypatch.setattr(database,"MIGRATIONS",database.MIGRATIONS[:28])
    with monkeypatch.context() as patch:
        patch.setattr(database,"MIGRATIONS",database.MIGRATIONS[:27])
        seed(path)
        q=select_questions(path,1,"T",synthetic=True,as_of=DAY,seed=3)
        s1=create_session(path,q)
        s2=create_session(path,q)
        for sid in (s2,s1):
            pos,shown=next_question(path,sid)
            label=next(l for l,c in zip("ABCD",shown.choices) if c[0]==shown.correct_choice)
            submit(path,sid,pos,label+"C",1)
        before=snapshot(path,"attempt")
        with closing(database.connect(path)) as db,db:
            db.execute("UPDATE attempt SET rowid=20 WHERE session_id=?",(s1,))
        before=snapshot(path,"attempt")
        with closing(database.connect(path)) as db:
            evidence=history(db,q[0].id)
    assert database.migrate(path)==[28]
    assert snapshot(path,"attempt")==before
    backup,=tmp_path.glob("old.db.schema-27-*.bak")
    assert snapshot(backup,"attempt")==before
    with closing(database.connect(path)) as db:
        assert history(db,q[0].id)==evidence
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    assert database.migrate(path)==[]
