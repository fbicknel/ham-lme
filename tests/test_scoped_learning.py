"""Scoped Learning sessions preserve identity, membership and lineage."""
from contextlib import closing
from dataclasses import replace
import json
import sqlite3

import pytest

from ham_lme import database, program_scope
from ham_lme.engine import select_questions
from ham_lme.pool_ingest import Assignment, QuestionRecord, SourceRevision, install_revision
from ham_lme.scoped_learning import create_scoped_session
from ham_lme.session import (create_session, next_question, submit, retake_session,
    review_session, mastery_report, discard_session, list_sessions, session_status)
from ham_lme.session_scope import examination_scope, session_ids_for_program
from ham_lme.synthetic import seed

DAY = "2026-12-10"
Q = QuestionRecord("q1","1","First?",(("A","one"),("B","two"),("C","three"),("D","four")),"A","page 1",True)
P = SourceRevision("provider","1","fixture",(Q,replace(Q,source_question="q2",wording="Second?")),
                   effective_from="2026-01-01",effective_to="2026-12-31")


@pytest.fixture
def scoped(sample_db):
    program_scope.create_program(sample_db,"security","Security",(("A","Alpha"),("B","Beta")),multi_qualification=True)
    install_revision(sample_db,P,b"fixture",assignments=(Assignment("security","A"),Assignment("security","B")))
    program_scope.select_program(sample_db,"security")
    return sample_db


def answer(path,sid):
    pos,q = next_question(path,sid)
    displayed = next(l for l,c in zip("ABCD",q.choices) if c[0]==q.correct_choice)
    assert submit(path,sid,pos,displayed+"C",1.0).correct
    return q.id


def test_scoped_population_and_telemetry(scoped):
    sid = create_scoped_session(scoped,None,("B","A"),as_of=DAY,seed=7,shuffle_questions=False)
    scope = examination_scope(scoped,sid)
    assert scope["program"]=="security" and scope["qualifications"]==["B","A"]
    assert scope["origin"]=="explicit" and scope["as_of"]==DAY and not scope["synthetic"]
    assert scope["memberships"]["A"]==scope["memberships"]["B"]
    ids = scope["memberships"]["A"]
    assert len(ids)==2
    with closing(database.connect(scoped)) as db:
        telemetry=json.loads(db.execute("SELECT selection_telemetry FROM exam_session WHERE id=?",(sid,)).fetchone()[0])
        assert telemetry["version"]==2 and telemetry["selected"]==ids
        assert [r[0] for r in db.execute("SELECT question_id FROM exam_question WHERE session_id=? ORDER BY position",(sid,))]==ids
    assert [answer(scoped,sid),answer(scoped,sid)]==ids
    assert session_status(scoped,sid)["completed"]


def test_adaptive_scope_and_shared_membership_report(scoped):
    sid = create_scoped_session(scoped,1,("A","B"),as_of=DAY,seed=3,adaptive=True)
    report=mastery_report(scoped,sid)
    assert report["population"]==1
    assert report["classes"]=={"A":{"population":1,"mastered":0},"B":{"population":1,"mastered":0}}
    with closing(database.connect(scoped)) as db:
        assert db.execute("SELECT count(*) FROM adaptive_candidate WHERE session_id=?",(sid,)).fetchone()[0]==2
    answer(scoped,sid)
    assert session_status(scoped,sid)["completed"]
    report=mastery_report(scoped,sid)
    assert report["mastered"]==1 and report["classes"]["A"]==report["classes"]["B"]=={"population":1,"mastered":1}


def test_retake_and_review_keep_scope_after_preference_and_revision_changes(scoped):
    sid=create_scoped_session(scoped,None,("A","B"),as_of=DAY,seed=7)
    original=examination_scope(scoped,sid)
    answer(scoped,sid);answer(scoped,sid)
    program_scope.set_multi_qualification(scoped,"security",False)
    program_scope.select_program(scoped,"amateur-radio")
    install_revision(scoped,replace(P,revision="2",effective_from="2027-01-01",
        effective_to="2027-12-31",questions=tuple(replace(q,status="retired") for q in P.questions)),b"retired")
    retake=retake_session(scoped,sid)
    review=review_session(scoped,sid)
    assert examination_scope(scoped,retake)==examination_scope(scoped,review)==original
    assert answer(scoped,retake) in original["memberships"]["A"]
    assert answer(scoped,review) in original["memberships"]["A"]
    assert session_ids_for_program(scoped,"security")==[review,retake,sid]


def test_adaptive_retake_keeps_scope(scoped):
    sid=create_scoped_session(scoped,1,("A",),as_of=DAY,adaptive=True,seed=3)
    retake=retake_session(scoped,sid)
    assert examination_scope(scoped,sid)==examination_scope(scoped,retake)
    assert next_question(scoped,sid)[1].id==next_question(scoped,retake)[1].id


@pytest.mark.parametrize("codes,count,synthetic", [(("A","B"),1,False),(("G",),1,False),
    (("A",),3,False),(("A",),1,True),(("A",),1,1)])
def test_scope_validation_and_failure_atomic(scoped,codes,count,synthetic):
    program_scope.set_multi_qualification(scoped,"security",False)
    before=list_sessions(scoped,include_archived=True)
    with pytest.raises(ValueError):
        create_scoped_session(scoped,count,codes,as_of=DAY,synthetic=synthetic)
    assert list_sessions(scoped,include_archived=True)==before
    with closing(database.connect(scoped)) as db:
        assert not db.execute("SELECT * FROM exam_scope").fetchall()


def test_explicit_radio_scope_and_legacy_history(scoped):
    legacy=create_session(scoped,select_questions(scoped,1,"T",synthetic=True,as_of=DAY,seed=7))
    radio=create_scoped_session(scoped,1,("T","G"),program_code="amateur-radio",synthetic=True,as_of=DAY,seed=7)
    generic=create_scoped_session(scoped,1,("A",),as_of=DAY,seed=7)
    assert examination_scope(scoped,legacy)["origin"]=="observed-legacy"
    assert examination_scope(scoped,legacy)["qualifications"]==["T"]
    assert examination_scope(scoped,radio)["qualifications"]==["T","G"]
    assert session_ids_for_program(scoped,"amateur-radio")==[radio,legacy]
    assert session_ids_for_program(scoped,"security")==[generic]
    assert len(list_sessions(scoped))==3


def test_scope_immutable_and_discard_cascades(scoped):
    sid=create_scoped_session(scoped,1,("A",),as_of=DAY)
    with closing(database.connect(scoped)) as db, db:
        with pytest.raises(sqlite3.IntegrityError,match="immutable"):
            db.execute("UPDATE exam_scope SET snapshot='{}' WHERE session_id=?",(sid,))
    discard_session(scoped,sid)
    with closing(database.connect(scoped)) as db:
        assert not db.execute("SELECT * FROM exam_scope").fetchall()
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_source_collision_not_deduplicated_by_official_id(scoped):
    install_revision(scoped,replace(P,source_namespace="other",questions=(Q,)),b"other",
                     assignments=(Assignment("security","A"),))
    sid=create_scoped_session(scoped,None,("A",),as_of=DAY,seed=7)
    ids=examination_scope(scoped,sid)["memberships"]["A"]
    assert len(ids)==3
    assert set(answer(scoped,sid) for _ in ids)==set(ids)


def test_scope_migration_retains_legacy_session(tmp_path,monkeypatch):
    path=tmp_path/"old.db"
    monkeypatch.setattr(database,"MIGRATIONS",database.MIGRATIONS[:26])
    with monkeypatch.context() as patch:
        patch.setattr(database,"MIGRATIONS",database.MIGRATIONS[:25])
        seed(path)
        sid=create_session(path,select_questions(path,2,"T",synthetic=True,as_of=DAY,seed=7),adaptive=True)
        answer(path,sid)
        with closing(database.connect(path)) as db:
            before={t:[tuple(r) for r in db.execute('SELECT * FROM "'+t+'" ORDER BY rowid')]
                    for t, in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    assert database.migrate(path)==[26]
    assert database.migrate(path)==[]
    with closing(database.connect(path)) as db:
        assert before=={t:[tuple(r) for r in db.execute('SELECT * FROM "'+t+'" ORDER BY rowid')] for t in before}
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert not db.execute("SELECT * FROM exam_scope").fetchall()
    assert examination_scope(path,sid)["origin"]=="observed-legacy"
    assert next_question(path,sid) is not None


def test_meter_uses_entire_shared_scope_and_refreshes_after_answer(scoped):
    from ham_lme.meter_display import LearningMeter
    from ham_lme.learn_o_meter import MeterCounts

    sid = create_scoped_session(scoped, 1, ("A", "B"), as_of=DAY, seed=7)
    meter = LearningMeter(scoped, sid)
    initial = meter.read(0)
    assert initial == MeterCounts(0, 0, 0, 2)
    assert meter.read(0) is initial
    answer(scoped, sid)
    assert meter.read(1) == MeterCounts(0, 0, 1, 1)
    assert LearningMeter(scoped, sid).read(1) == meter.read(1)
