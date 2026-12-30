"""Practice evidence, category isolation, and migration regressions."""
from contextlib import closing
from dataclasses import replace
import sqlite3
import pytest

from ham_lme import database, practice_session as practice, practice_definition as definitions
from ham_lme import session, program_scope
from ham_lme.answer_formats import ChoiceResponse
from ham_lme.catalog import eligible_question_ids
from ham_lme.export import export_session
from ham_lme.instruction import access_instruction
from ham_lme.pool_ingest import Assignment, ChoiceQuestionRecord, SourceRevision, install_revision
from ham_lme.retention import history
from ham_lme.retention_state import reconstruct
from ham_lme.scoped_learning import create_scoped_session
from ham_lme.synthetic import seed

DAY="2026-12-10"
Q=ChoiceQuestionRecord("q1","1","Select all",(("a","A"),("b","B"),("c","C")),
                       "multiple-selection",("a","c"),"p1",False)
SOURCE=SourceRevision("practice-evidence","1","fixture",(Q,),effective_from="2020-01-01")


def prepare(path):
    program_scope.create_program(path,"security","Security",(("basic","Basic"),))
    install_revision(path,SOURCE,b"fixture",assignments=(Assignment("security","basic"),))
    with closing(database.connect(path)) as db:
        qid,=eligible_question_ids(db,"security",("basic",),as_of=DAY)
    return qid,definitions.create_definition(path,"security",("basic",),"Practice",fixed_ids=(qid,),as_of=DAY)


@pytest.fixture
def fixture(sample_db):
    return (sample_db,*prepare(sample_db))


def status(path,qid):
    with closing(database.connect(path)) as db:
        row=db.execute("SELECT status,level FROM question_mastery WHERE question_id=?",(qid,)).fetchone()
        return tuple(row) if row else None


def events(path,qid):
    with closing(database.connect(path)) as db:
        return history(db,qid)


def mark_time(path,sid,day):
    with closing(database.connect(path)) as db,db:
        db.execute("UPDATE attempt SET answered_at=? WHERE session_id=?",(f"2026-12-{day:02d} 00:00:00",sid))


def learn(path,*,correct=True,adaptive=True):
    sid=create_scoped_session(path,1,("basic",),program_code="security",as_of=DAY,
                              adaptive=adaptive,shuffle_answers=False)
    pos,q=session.next_question(path,sid)
    result=session.submit_choice(path,sid,pos,ChoiceResponse((1,3) if correct else (2,)),"C",1)
    assert result.correct==correct
    return sid


def take(path,did,correct=True):
    sid=practice._start_fixed(path,did,as_of=DAY)
    pos,q=practice.next_question(path,sid)
    result=practice.submit(path,sid,pos,ChoiceResponse((1,3) if correct else (2,)),1.0)
    assert result.correct==correct and result.confidence is None
    assert practice.next_question(path,sid) is None
    assert practice.load_attempts(path,sid)==[result]
    return sid


def test_correct_unseen_practice_is_neutral(fixture):
    path,qid,did=fixture
    sid=take(path,did)
    assert status(path,qid) is None
    event,=events(path,qid)
    assert event.practice and event.correct and not event.qualifies
    assert event.confidence is None and event.mastery_status is None
    assert reconstruct((event,)) is None
    with closing(database.connect(path)) as db:
        assert db.execute("SELECT confidence FROM attempt WHERE session_id=?",(sid,)).fetchone()[0] is None
        assert not db.execute("SELECT 1 FROM mastery_event WHERE session_id=?",(sid,)).fetchone()
        assert not db.execute("SELECT 1 FROM mastery_policy WHERE session_id=?",(sid,)).fetchone()


def test_incorrect_unseen_practice_creates_weak_evidence(fixture):
    path,qid,did=fixture
    take(path,did,False)
    assert status(path,qid)==("reinforcing",0)
    take(path,did)
    assert status(path,qid)==("reinforcing",0)
    assert reconstruct(events(path,qid)) is None


@pytest.mark.parametrize("day,expected",[(2,2),(3,4),(5,8)])
def test_correct_mastered_practice_respects_spacing(fixture,day,expected):
    path,qid,did=fixture
    learning=learn(path)
    mark_time(path,learning,1)
    assert status(path,qid)==("mastered",4)
    sid=take(path,did)
    mark_time(path,sid,day)
    assert status(path,qid)==("mastered",4)
    assert reconstruct(events(path,qid)).interval_days==expected


def test_failure_episode_not_closed_by_correct_practice(fixture):
    path,qid,did=fixture
    learning=learn(path)
    mark_time(path,learning,1)
    fail=take(path,did,False)
    mark_time(path,fail,3)
    failed=reconstruct(events(path,qid))
    assert failed.consecutive_failures==1
    assert failed.interval_days==pytest.approx(1.6)
    assert status(path,qid)==("reinforcing",0)
    success=take(path,did)
    mark_time(path,success,6)
    assert reconstruct(events(path,qid))==failed
    assert status(path,qid)==("reinforcing",0)
    practice.discard(path,fail)
    assert status(path,qid)==("mastered",4)
    assert reconstruct(events(path,qid)).interval_days==10
    practice.discard(path,success)
    assert reconstruct(events(path,qid)).interval_days==2


def test_discard_learning_replays_practice_without_manufacturing_mastery(fixture):
    path,qid,did=fixture
    sid=learn(path)
    take(path,did)
    session.discard_session(path,sid)
    assert status(path,qid) is None
    assert reconstruct(events(path,qid)) is None


def test_reinforcement_level_not_advanced_by_correct_practice(fixture):
    path,qid,did=fixture
    learn(path,correct=False,adaptive=False)
    assert status(path,qid)==("reinforcing",0)
    take(path,did)
    assert status(path,qid)==("reinforcing",0)


def test_category_isolation(fixture,tmp_path):
    path,qid,did=fixture
    sid=practice._start_fixed(path,did,as_of=DAY)
    assert session.list_sessions(path)==[]
    with pytest.raises(ValueError,match="No unfinished"):
        session.latest_unfinished(path)
    for call in (lambda:session.next_question(path,sid),
                 lambda:session.submit_choice(path,sid,0,ChoiceResponse((1,3)),"C",1),
                 lambda:session.retake_session(path,sid),
                 lambda:session.review_session(path,sid),
                 lambda:session.discard_session(path,sid),
                 lambda:session.resolve_session(path,sid),
                 lambda:access_instruction(path,sid,0),
                 lambda:export_session(path,sid,tmp_path/"forbidden.json")):
        with pytest.raises(ValueError,match="Practice"):
            call()
    assert not (tmp_path/"forbidden.json").exists()
    assert practice.load_attempts(path,sid)==[]
    legacy=learn(path,adaptive=False)
    with pytest.raises(ValueError,match="Unknown Practice"):
        practice.submit(path,legacy,0,ChoiceResponse((1,3)),1)


@pytest.mark.parametrize("elapsed",[True,-1,float("inf"),float("nan"),"1"])
def test_invalid_practice_timing_no_write(fixture,elapsed):
    path,qid,did=fixture
    sid=practice._start_fixed(path,did,as_of=DAY)
    with pytest.raises(ValueError):
        practice.submit(path,sid,0,ChoiceResponse((1,3)),elapsed)
    assert not events(path,qid)


@pytest.mark.parametrize("position",[True,-1,1])
def test_invalid_or_out_of_order_position(fixture,position):
    path,qid,did=fixture
    sid=practice._start_fixed(path,did,as_of=DAY)
    with pytest.raises(ValueError):
        practice.submit(path,sid,position,ChoiceResponse((1,3)),1)
    assert not events(path,qid)


def test_duplicate_submission_and_invalid_response(fixture):
    path,qid,did=fixture
    sid=practice._start_fixed(path,did,as_of=DAY)
    with pytest.raises(ValueError):
        practice.submit(path,sid,0,ChoiceResponse((4,)),1)
    assert not events(path,qid)
    practice.submit(path,sid,0,ChoiceResponse((1,3)),1)
    with pytest.raises(ValueError):
        practice.submit(path,sid,0,ChoiceResponse((2,)),1)
    assert len(events(path,qid))==1


def test_db_confidence_category_constraints(fixture):
    path,qid,did=fixture
    sid=practice._start_fixed(path,did,as_of=DAY)
    learning=create_scoped_session(path,1,("basic",),program_code="security",as_of=DAY)
    with closing(database.connect(path)) as db,db:
        sql="""INSERT INTO attempt(session_id,position,confidence,correct,elapsed_seconds)
               VALUES (?,0,?,1,1)"""
        for args in ((sid,"C"),(learning,None)):
            with pytest.raises(sqlite3.IntegrityError,match="category"):
                db.execute(sql,args)
        with pytest.raises(sqlite3.IntegrityError,match="category"):
            db.execute("DELETE FROM practice_session WHERE session_id=?",(sid,))
    practice.submit(path,sid,0,ChoiceResponse((1,3)),1)
    with closing(database.connect(path)) as db:
        with pytest.raises(sqlite3.IntegrityError,match="category"):
            db.execute("UPDATE attempt SET confidence='C' WHERE session_id=?",(sid,))
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_stale_fixed_definition_rejected(fixture):
    path,qid,did=fixture
    install_revision(path,replace(SOURCE,revision="2",questions=(replace(Q,source_revision="2",wording="Changed"),),
                                 effective_from="2026-01-01"),b"changed")
    with pytest.raises(ValueError,match="no longer eligible"):
        practice._start_fixed(path,did,as_of=DAY)
    assert session.list_sessions(path)==[] and not events(path,qid)


def test_overlapping_adaptive_failure_fails_closed(fixture):
    path,qid,did=fixture
    learning=create_scoped_session(path,1,("basic",),program_code="security",as_of=DAY,adaptive=True)
    sid=practice._start_fixed(path,did,as_of=DAY)
    with pytest.raises(ValueError,match="overlapping"):
        practice.submit(path,sid,0,ChoiceResponse((2,)),1)
    assert not events(path,qid)
    session.discard_session(path,learning)
    practice.submit(path,sid,0,ChoiceResponse((2,)),1)
    assert status(path,qid)==("reinforcing",0)


def test_legacy_radio_practice_roundtrip(sample_db):
    with closing(database.connect(sample_db)) as db:
        qid=eligible_question_ids(db,"amateur-radio",("T",),as_of=DAY,synthetic=True)[0]
    did=definitions.create_definition(sample_db,"amateur-radio",("T",),"Radio practice",
                                     fixed_ids=(qid,),synthetic=True,as_of=DAY)
    sid=practice._start_fixed(sample_db,did,as_of=DAY)
    pos,q=practice.next_question(sample_db,sid)
    answer=ChoiceResponse((next(i for i,c in enumerate(q.choices,1) if c[0]==q.correct_choice),))
    result=practice.submit(sample_db,sid,pos,answer,2)
    assert result.correct and practice.load_attempts(sample_db,sid)==[result]
    assert status(sample_db,qid) is None


def test_migration_29_to_30_preserves_learning_rowids_and_typed_responses(tmp_path,monkeypatch):
    path=tmp_path/"old.db"
    monkeypatch.setattr(database,"MIGRATIONS",database.MIGRATIONS[:30])
    with monkeypatch.context() as patch:
        patch.setattr(database,"MIGRATIONS",database.MIGRATIONS[:29])
        seed(path)
        prepare(path)
        sid=learn(path)
        with closing(database.connect(path)) as db,db:
            db.execute("UPDATE attempt SET rowid=30 WHERE session_id=?",(sid,))
        old=session.load_attempts(path,sid)
        with closing(database.connect(path)) as db:
            before=[tuple(r) for r in db.execute("SELECT rowid,* FROM attempt")]
            typed=[tuple(r) for r in db.execute("SELECT * FROM typed_attempt")]
    assert database.migrate(path)==[30]
    assert database.migrate(path)==[]
    assert session.load_attempts(path,sid)==old
    with closing(database.connect(path)) as db:
        assert [tuple(r) for r in db.execute("SELECT rowid,* FROM attempt")]==before
        assert [tuple(r) for r in db.execute("SELECT * FROM typed_attempt")]==typed
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    backup,=tmp_path.glob("old.db.schema-29-*.bak")
    assert session.load_attempts(backup,sid)==old


def test_correct_practice_preserves_conventional_mastery_without_creating_anchor(fixture):
    path,qid,did=fixture
    learning=learn(path,adaptive=False)
    mark_time(path,learning,1)
    assert status(path,qid)==("mastered",4)
    assert reconstruct(events(path,qid)) is None
    sid=take(path,did)
    mark_time(path,sid,10)
    assert status(path,qid)==("mastered",4)
    assert reconstruct(events(path,qid)) is None
    assert events(path,qid)[-1].confidence is None


def test_meter_counts_typed_practice_without_granting_mastery(fixture):
    from ham_lme.learn_o_meter import MeterCounts, stored_meter

    path, qid, did = fixture
    take(path, did)
    with closing(database.connect(path)) as db:
        assert stored_meter(db, [qid], 3) == MeterCounts(0, 0, 1, 0)
        assert status(path, qid) is None
        take(path, did, False)
        take(path, did)
        assert stored_meter(db, [qid], 3) == MeterCounts(1, 0, 0, 0)
