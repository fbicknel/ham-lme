"""Practice population, override authorization, timing and migration."""
from contextlib import closing
from dataclasses import replace
import sqlite3

import pytest

from ham_lme import database, practice_definition as definitions, practice_session as practice
from ham_lme import program_scope, session
from ham_lme.answer_formats import ChoiceResponse
from ham_lme.catalog import eligible_question_ids
from ham_lme.pool_ingest import Assignment, ChoiceQuestionRecord, SourceRevision, install_revision
from ham_lme.session_scope import examination_scope
from ham_lme.synthetic import seed

DAY="2026-12-10"
Q=ChoiceQuestionRecord("q1","1","True?",(("yes","Yes"),("no","No")),
                       "single-choice",("yes",),"p1",False)
Q2=replace(Q,source_question="q2",wording="Other?",shuffle_safe=True)
Q3=replace(Q,source_question="q3",wording="Third?")
SOURCE=SourceRevision("launch-fixture","1","fixture",(Q,Q2,Q3),effective_from="2020-01-01",divisible=True)


def prepare(path):
    program_scope.create_program(path,"math","Math",(("alpha","Alpha"),("beta","Beta")))
    install_revision(path,SOURCE,b"fixture",assignments=(
        Assignment("math","alpha",("q1","q2")),Assignment("math","beta",("q2","q3"))))
    with closing(database.connect(path)) as db:
        return eligible_question_ids(db,"math",("alpha","beta"),as_of=DAY)


@pytest.fixture
def fixture(sample_db):
    return sample_db,prepare(sample_db)


def define(path,**kw):
    return definitions.create_definition(path,"math",("alpha","beta"),"Practice",as_of=DAY,**kw)


def population(path,sid):
    with closing(database.connect(path)) as db:
        return [session._decode(r[0]) for r in db.execute(
            "SELECT snapshot FROM exam_question WHERE session_id=? ORDER BY position",(sid,))]


def count_sessions(path):
    with closing(database.connect(path)) as db:
        return db.execute("SELECT count(*) FROM exam_session").fetchone()[0]


def answer(q):
    return ChoiceResponse(tuple(i for i,c in enumerate(q.choices,1) if c[0] in q.key.correct_ids))


def test_generated_union_and_persisted_scope(fixture,monkeypatch):
    path,ids=fixture
    did=define(path,count=3)
    # Sampling must receive the deduplicated eligible union, not duplicated memberships.
    class RNG:
        def sample(self,population,count):
            assert population==sorted(ids) and count==3
            return list(reversed(population))
    monkeypatch.setattr(practice,"SystemRandom",RNG)
    sid=practice.start(path,did)
    assert [q.id for q in population(path,sid)]==list(ids)
    scope=examination_scope(path,sid)
    assert scope["memberships"]=={"alpha":list(ids[:2]),"beta":list(ids[1:])}
    assert practice.status(path,sid)["total"]==3
    assert session.list_sessions(path)==[]


def test_generated_resolves_current_revisions_at_launch(fixture):
    path,ids=fixture
    did=define(path,count=3)
    install_revision(path,replace(SOURCE,revision="2",effective_from="2026-01-01",
        questions=(replace(Q,source_revision="2",wording="Revised?"),Q2,Q3)),b"revised")
    sid=practice.start(path,did)
    shown=population(path,sid)
    assert len(shown)==3 and ids[0] not in {q.id for q in shown}
    assert any(q.wording=="Revised?" for q in shown)


def test_generated_shrink_rejects_atomically(fixture):
    path,ids=fixture
    did=define(path,count=3)
    install_revision(path,replace(SOURCE,revision="2",effective_from="2026-01-01",
        questions=(replace(Q,status="retired"),Q2,Q3)),b"retired")
    with pytest.raises(ValueError,match="smaller"):
        practice.start(path,did)
    assert count_sessions(path)==0


@pytest.mark.parametrize("overrides",[
    {"shuffle_questions":True},{"shuffle_answers":False},{"time_limit_seconds":None},
    {"count":1},{"qualification_codes":["alpha"]},{"synthetic":True},["shuffle_answers"],
])
def test_locked_options_rejected_without_session(fixture,overrides):
    path,_=fixture
    did=define(path,count=2)
    with pytest.raises(ValueError,match="override"):
        practice.start(path,did,overrides=overrides)
    assert count_sessions(path)==0


@pytest.mark.parametrize("overrides",[
    {"shuffle_answers":1},{"shuffle_questions":"true"},{"time_limit_seconds":True},
    {"time_limit_seconds":0},{"time_limit_seconds":86401},{"time_limit_seconds":1.5},
])
def test_allowed_options_still_validate_type_and_bounds(fixture,overrides):
    path,_=fixture
    did=define(path,count=2,allow_overrides=definitions.OVERRIDABLE)
    with pytest.raises(ValueError):
        practice.start(path,did,overrides=overrides)
    assert count_sessions(path)==0


@pytest.mark.parametrize("kind",["fixed","generated"])
def test_permitted_shuffle_respects_source_safety(fixture,monkeypatch,kind):
    path,ids=fixture
    options={"fixed_ids":ids} if kind=="fixed" else {"count":3}
    did=define(path,**options,allow_overrides=("shuffle_answers","shuffle_questions"))
    class RNG:
        def sample(self,population,count):
            return list(reversed(population))[:count]
        def shuffle(self,items):
            items.reverse()
    monkeypatch.setattr(practice,"SystemRandom",RNG)
    sid=practice.start(path,did,overrides={"shuffle_answers":True,"shuffle_questions":True})
    shown=population(path,sid)
    assert [q.id for q in shown]==list(reversed(ids))
    by_id={q.id:q for q in shown}
    assert by_id[ids[0]].choices==Q.choices
    assert by_id[ids[1]].choices==tuple(reversed(Q2.choices))
    assert by_id[ids[2]].choices==Q3.choices
    s=practice.status(path,sid)
    assert s["shuffle_answers"] and s["shuffle_questions"]
    assert not definitions.read_definition(path,did)["shuffle_answers"]


def test_timeout_persists_across_calls_without_unanswered_evidence(fixture,monkeypatch):
    path,_=fixture
    did=define(path,count=3,time_limit_seconds=10)
    clock=[1000.0]
    monkeypatch.setattr(practice,"_now",lambda:clock[0])
    sid=practice.start(path,did)
    pos,q=practice.next_question(path,sid)
    clock[0]=1009.9
    practice.submit(path,sid,pos,answer(q),1)
    assert practice.status(path,sid)["answered"]==1
    pos,q=practice.next_question(path,sid)
    clock[0]=1010
    with pytest.raises(ValueError,match="expired"):
        practice.submit(path,sid,pos,answer(q),0)
    clock[0]=1001
    s=practice.status(path,sid)
    assert s["completed"] and s["outcome"]=="expired" and s["answered"]==1
    assert s["deadline"]==1010 and practice.next_question(path,sid) is None
    assert len(practice.load_attempts(path,sid))==1
    with closing(database.connect(path)) as db:
        assert db.execute("SELECT count(*) FROM attempt WHERE session_id=?",(sid,)).fetchone()[0]==1
    practice.discard(path,sid)
    assert count_sessions(path)==0


def test_timeout_on_resume_and_clock_before_start(fixture,monkeypatch):
    path,_=fixture
    clock=[1000.]
    monkeypatch.setattr(practice,"_now",lambda:clock[0])
    did=define(path,count=1,time_limit_seconds=10)
    sid=practice.start(path,did)
    clock[0]=999
    assert practice.next_question(path,sid) is None
    assert practice.status(path,sid)["outcome"]=="expired"
    assert practice.load_attempts(path,sid)==[]


def test_permitted_time_override_and_untimed_completion(fixture,monkeypatch):
    path,_=fixture
    did=define(path,count=1,time_limit_seconds=10,allow_overrides=("time_limit_seconds",))
    clock=[1000.]
    monkeypatch.setattr(practice,"_now",lambda:clock[0])
    sid=practice.start(path,did,overrides={"time_limit_seconds":None})
    clock[0]=5000
    pos,q=practice.next_question(path,sid)
    practice.submit(path,sid,pos,answer(q),20)
    assert practice.status(path,sid)["outcome"]=="completed"
    assert practice.status(path,sid)["deadline"] is None
    sid2=practice.start(path,did,overrides={"time_limit_seconds":60})
    assert practice.status(path,sid2)["deadline"]==5060
    assert definitions.read_definition(path,did)["time_limit_seconds"]==10


def test_persisted_options_cannot_be_modified_or_replaced(fixture):
    path,_=fixture
    sid=practice.start(path,define(path,count=1,time_limit_seconds=60))
    before=practice.status(path,sid)
    with closing(database.connect(path)) as db:
        for sql in ("UPDATE practice_launch SET time_limit_seconds=NULL WHERE session_id=?",
                    "DELETE FROM practice_launch WHERE session_id=?",
                    "INSERT OR REPLACE INTO practice_launch SELECT * FROM practice_launch WHERE session_id=?"):
            with pytest.raises(sqlite3.IntegrityError,match="immutable|retained"):
                db.execute(sql,(sid,))
    assert practice.status(path,sid)==before


def test_generated_snapshot_limit_no_session(fixture,monkeypatch):
    path,_=fixture
    did=define(path,count=3)
    monkeypatch.setattr(practice,"MAX_SNAPSHOT_BYTES",10)
    with pytest.raises(ValueError,match="size limit"):
        practice.start(path,did)
    assert count_sessions(path)==0


def test_migration_30_to_31_retains_untimed_practice(tmp_path,monkeypatch):
    path=tmp_path/"old.db"
    with monkeypatch.context() as patch:
        patch.setattr(database,"MIGRATIONS",database.MIGRATIONS[:30])
        seed(path)
        ids=prepare(path)
        did=define(path,fixed_ids=ids,shuffle_questions=True)
        sid=practice._start_fixed(path,did,as_of=DAY)
        pos,q=practice.next_question(path,sid)
        practice.submit(path,sid,pos,answer(q),1)
        attempts=practice.load_attempts(path,sid)
        shown=population(path,sid)
    assert database.migrate(path)==[31] and database.migrate(path)==[]
    assert practice.load_attempts(path,sid)==attempts and population(path,sid)==shown
    s=practice.status(path,sid)
    assert s["shuffle_questions"] and s["time_limit_seconds"] is None and s["answered"]==1
    with closing(database.connect(path)) as db:
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    backup,=tmp_path.glob("old.db.schema-30-*.bak")
    assert practice.load_attempts(backup,sid)==attempts
