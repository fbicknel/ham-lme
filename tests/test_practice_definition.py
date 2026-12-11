"""Practice definitions: immutable populations, locked settings and trust boundaries."""
from contextlib import closing
from dataclasses import replace
import json
import sqlite3

import pytest

from ham_lme import cli, database, practice_definition as practice, program_scope
from ham_lme.catalog import eligible_question_ids
from ham_lme.engine import select_questions
from ham_lme.pool_ingest import Assignment, ChoiceQuestionRecord, SourceRevision, install_revision
from ham_lme.session import create_session, next_question, submit, load_attempts, list_sessions
from ham_lme.synthetic import seed

DAY="2026-12-10"
Q=ChoiceQuestionRecord("q1","1","True?",(("yes","Yes"),("no","No")),
                      "single-choice",("yes",),"p1")
Q2=ChoiceQuestionRecord("q2","1","Select all",(("a","A"),("b","B"),("c","C")),
                       "multiple-selection",("a","c"),"p2")
SOURCE=SourceRevision("practice-fixture","1","fixture",(Q,Q2),
                      effective_from="2020-01-01")


@pytest.fixture
def scoped(sample_db):
    program_scope.create_program(sample_db,"security","Security",(("alpha","Alpha"),("beta","Beta")))
    install_revision(sample_db,SOURCE,b"original",assignments=(
        Assignment("security","alpha"),Assignment("security","beta")))
    return sample_db


def eligible(path,program="security",codes=("alpha","beta"),synthetic=False):
    with closing(database.connect(path)) as db:
        return eligible_question_ids(db,program,codes,as_of=DAY,synthetic=synthetic)


def create(path,**kwargs):
    return practice.create_definition(path,"security",("alpha","beta"),"Local practice",
                                      as_of=DAY,**kwargs)


def test_generated_definition_independent_of_learning_policy_and_mastery(scoped):
    with closing(database.connect(scoped)) as db:
        assert not program_scope.program_scope(db,"security").multi_qualification
    did=create(scoped,count=2)
    d=practice.read_definition(scoped,did)
    assert d["program_code"]=="security" and d["qualifications"]==["alpha","beta"]
    assert d["authority"]=="local" and d["population_kind"]=="generated"
    assert d["question_count"]==2 and not d["fixed_questions"]
    assert d["fixed_memberships"] is None and d["allow_overrides"]==[]
    assert d["fixed_shuffle_safe"]=={}
    assert not d["shuffle_answers"] and not d["shuffle_questions"]
    assert d["time_limit_seconds"] is None
    assert list_sessions(scoped)==[]


def test_fixed_population_frozen_after_revision_and_preference_change(scoped):
    ids=eligible(scoped)
    did=create(scoped,fixed_ids=list(reversed(ids)),shuffle_questions=True,
               time_limit_seconds=120,allow_overrides=("shuffle_answers",))
    d=practice.read_definition(scoped,did)
    assert [q["id"] for q in d["fixed_questions"]]==list(reversed(ids))
    assert d["fixed_memberships"]=={"alpha":list(ids),"beta":list(ids)}
    assert {q["key"]["kind"] for q in d["fixed_questions"]}=={"single-choice","multiple-selection"}
    assert d["shuffle_questions"] and not d["shuffle_answers"]
    assert d["time_limit_seconds"]==120 and d["allow_overrides"]==["shuffle_answers"]
    install_revision(scoped,replace(SOURCE,revision="2",questions=(replace(Q,source_revision="2",wording="Changed?"),Q2),
                                     effective_from="2026-01-01"),b"changed")
    program_scope.select_program(scoped,"security")
    program_scope.rename_qualification(scoped,"security","alpha","New label")
    assert eligible(scoped)!=ids
    assert practice.read_definition(scoped,did)==d
    assert list_sessions(scoped)==[]


def test_radio_fixed_population_retains_original_order(sample_db):
    ids=eligible(sample_db,"amateur-radio",("T",),True)
    did=practice.create_definition(sample_db,"amateur-radio",("T",),"Radio",
        fixed_ids=ids[:2],synthetic=True,as_of=DAY)
    d=practice.read_definition(sample_db,did)
    assert [q["id"] for q in d["fixed_questions"]]==list(ids[:2])
    assert all("correct_choice" in q and "key" not in q for q in d["fixed_questions"])
    # Freeze legacy shuffle restrictions as well as typed ones.
    did2=practice.create_definition(sample_db,"amateur-radio",("T",),"Order sensitive",
        fixed_ids=(ids[8],),synthetic=True,as_of=DAY,shuffle_answers=True)
    assert practice.read_definition(sample_db,did2)["fixed_shuffle_safe"]=={str(ids[8]):False}


@pytest.mark.parametrize("options",[
    {},{"count":1,"fixed_ids":[1]}, {"count":0},{"count":True},{"count":10001},
    {"count":3},{"fixed_ids":[]},{"fixed_ids":[True]},{"fixed_ids":[1,1]},
    {"fixed_ids":[2**63]},{"fixed_ids":[999999]},
    {"count":1,"synthetic":True},{"count":1,"shuffle_answers":1},
    {"count":1,"time_limit_seconds":True},{"count":1,"time_limit_seconds":86401},
    {"count":1,"time_limit_seconds":0},{"count":1,"allow_overrides":("count",)},
    {"count":1,"allow_overrides":("shuffle_answers","shuffle_answers")},
    {"count":1,"allow_overrides":"shuffle_answers"},
])
def test_invalid_definition_no_write(scoped,options):
    with pytest.raises(ValueError):
        create(scoped,**options)
    assert practice.list_definitions(scoped)==[] and list_sessions(scoped)==[]


@pytest.mark.parametrize("codes",[(),("alpha","alpha"),("missing",),"alpha",("alpha\n",)])
def test_invalid_qualification_scope(scoped,codes):
    with pytest.raises(ValueError):
        practice.create_definition(scoped,"security",codes,"Practice",count=1,as_of=DAY)
    assert practice.list_definitions(scoped)==[]


@pytest.mark.parametrize("label",[""," ", "x"*161,"malicious\x1b[2J","line\nfeed"])
def test_invalid_label_no_mutation(scoped,label):
    with pytest.raises(ValueError):
        practice.create_definition(scoped,"security",("alpha",),label,count=1,as_of=DAY)
    assert practice.list_definitions(scoped)==[]


def test_definition_size_limit_atomic(scoped,monkeypatch):
    monkeypatch.setattr(practice,"MAX_SNAPSHOT_BYTES",100)
    with pytest.raises(ValueError,match="size limit"):
        create(scoped,fixed_ids=eligible(scoped))
    assert practice.list_definitions(scoped)==[]


def test_sql_like_label_and_filter_are_literal(scoped):
    label="O'Reilly; DELETE FROM practice_definition; --"
    did=practice.create_definition(scoped,"security",("alpha",),label,count=1,as_of=DAY)
    assert practice.read_definition(scoped,did)["label"]==label
    assert practice.list_definitions(scoped,program_code="' OR 1=1 --")==[]
    assert len(practice.list_definitions(scoped))==1


def test_definition_database_immutability(scoped):
    did=create(scoped,count=1)
    before=practice.read_definition(scoped,did)
    with closing(database.connect(scoped)) as db:
        for sql in ("UPDATE practice_definition SET label='changed' WHERE id=?",
                    "DELETE FROM practice_definition WHERE id=?",
                    "INSERT OR REPLACE INTO practice_definition SELECT * FROM practice_definition WHERE id=?"):
            with pytest.raises(sqlite3.IntegrityError,match="immutable|retained"):
                db.execute(sql,(did,))
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    assert practice.read_definition(scoped,did)==before


def test_cli_definitions_and_redacted_inspection(scoped,capsys):
    prefix=["--db",str(scoped),"admin","practice"]
    def command(*args):
        cli.main(prefix+list(args))
        return json.loads(capsys.readouterr().out)
    ids=eligible(scoped)
    result=command("create","security","Fixed","--qualification","alpha",
                   "--question-id",str(ids[0]),"--seconds","60","--allow-override","shuffle_answers")
    assert result["fixed_question_ids"]==[ids[0]] and "fixed_questions" not in result
    did=result["id"]
    assert command("inspect",str(did))==result
    rows=command("list","--program","security")
    assert len(rows)==1 and rows[0]["id"]==did and "snapshot" not in rows[0]
    assert command("list","--program","missing")==[]
    assert list_sessions(scoped)==[]


def test_migration_28_to_29_preserves_learner_evidence(tmp_path,monkeypatch):
    path=tmp_path/"old.db"
    monkeypatch.setattr(database,"MIGRATIONS",database.MIGRATIONS[:29])
    with monkeypatch.context() as patch:
        patch.setattr(database,"MIGRATIONS",database.MIGRATIONS[:28])
        seed(path)
        questions=select_questions(path,1,"T",synthetic=True,as_of=DAY,seed=7)
        sid=create_session(path,questions)
        pos,q=next_question(path,sid)
        answer=next(l for l,c in zip("ABCD",q.choices) if c[0]==q.correct_choice)
        submit(path,sid,pos,answer+"C",1.0)
        attempts=load_attempts(path,sid)
        with closing(database.connect(path)) as db:
            before=[tuple(r) for r in db.execute("SELECT rowid,* FROM attempt ORDER BY rowid")]
    assert database.migrate(path)==[29]
    assert database.migrate(path)==[]
    assert load_attempts(path,sid)==attempts and practice.list_definitions(path)==[]
    with closing(database.connect(path)) as db:
        assert [tuple(r) for r in db.execute("SELECT rowid,* FROM attempt ORDER BY rowid")]==before
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    backup,=tmp_path.glob("old.db.schema-28-*.bak")
    assert load_attempts(backup,sid)==attempts
