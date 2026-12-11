"""Program preference, capability and migration regressions."""
from contextlib import closing
import sqlite3

import pytest

from ham_lme import catalog, database, program_scope as scope
from ham_lme.engine import select_questions
from ham_lme.session import create_session, next_question, submit
from ham_lme.synthetic import seed

QUALS = (("T","Foundation"), ("A","Advanced"))


def read(path):
    with closing(database.connect(path)) as db:
        return scope.active_scope(db)


def snapshot(path, tables=None):
    with closing(database.connect(path)) as db:
        if tables is None:
            tables = [r[0] for r in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        return {t: [tuple(r) for r in db.execute('SELECT * FROM "'+t+'" ORDER BY rowid')]
                for t in tables}


def test_legacy_default_and_multi_scope(sample_db):
    assert read(sample_db) == scope.ProgramScope("amateur-radio", True)
    with closing(database.connect(sample_db)) as db:
        assert scope.validate_selection(db, ("T","G","E")) == ("amateur-radio",("T","G","E"))


def test_create_program_defaults_and_persistent_switch(sample_db):
    before = read(sample_db)
    assert scope.create_program(sample_db,"security","Security",QUALS) == scope.ProgramScope("security",False)
    assert read(sample_db) == before
    assert scope.select_program(sample_db,"security") == scope.ProgramScope("security",False)
    assert read(sample_db) == scope.ProgramScope("security",False)
    with closing(database.connect(sample_db)) as db:
        assert [q.code for q in catalog.qualifications(db,"security")] == ["T","A"]
        assert scope.validate_selection(db,("T",)) == ("security",("T",))
        with pytest.raises(ValueError, match="only one"):
            scope.validate_selection(db,("T","A"))
    scope.select_program(sample_db,"amateur-radio")
    assert read(sample_db) == before


def test_multi_qualification_at_creation_and_edit(sample_db):
    scope.create_program(sample_db,"security","Security",QUALS,multi_qualification=True)
    scope.select_program(sample_db,"security")
    before = snapshot(sample_db)
    with closing(database.connect(sample_db)) as db:
        assert scope.validate_selection(db,("A","T")) == ("security",("A","T"))
    assert scope.set_multi_qualification(sample_db,"security",False) == scope.ProgramScope("security",False)
    after = snapshot(sample_db)
    assert {k:v for k,v in after.items() if k!="program_scope_policy"} == {
            k:v for k,v in before.items() if k!="program_scope_policy"}
    with closing(database.connect(sample_db)) as db:
        with pytest.raises(ValueError,match="only one"):
            scope.validate_selection(db,("A","T"))
        assert scope.validate_selection(db,("G","E"),program_code="amateur-radio") == (
                "amateur-radio",("G","E"))


@pytest.mark.parametrize("codes", [(), ("T","T"), ("G",), "T", ("",), (None,)])
def test_invalid_scope_selection(sample_db,codes):
    scope.create_program(sample_db,"security","Security",QUALS)
    scope.select_program(sample_db,"security")
    with closing(database.connect(sample_db)) as db:
        with pytest.raises(ValueError):
            scope.validate_selection(db,codes)


@pytest.mark.parametrize("code,label,quals,multi", [
    ("","Empty",QUALS,False), ("x"," ",QUALS,False),
    ("x","X",(("A","a"),("A","b")),False),
    ("x","X",(("A",""),),False), ("x","X",QUALS,1),
    ("amateur-radio","Duplicate",QUALS,False),
])
def test_invalid_program_creation_atomic(sample_db,code,label,quals,multi):
    before = snapshot(sample_db)
    with pytest.raises(ValueError):
        scope.create_program(sample_db,code,label,quals,multi_qualification=multi)
    assert snapshot(sample_db) == before


def test_empty_program_cannot_select_qualification(sample_db):
    scope.create_program(sample_db,"empty","Empty")
    scope.select_program(sample_db,"empty")
    with closing(database.connect(sample_db)) as db:
        with pytest.raises(ValueError,match="Unknown qualification"):
            scope.validate_selection(db,("T",))


def test_invalid_preference_and_policy_unchanged(sample_db):
    before = snapshot(sample_db)
    with pytest.raises(ValueError,match="Unknown program"):
        scope.select_program(sample_db,"missing")
    with pytest.raises(ValueError,match="Unknown program"):
        scope.set_multi_qualification(sample_db,"missing",True)
    with pytest.raises(ValueError,match="boolean"):
        scope.set_multi_qualification(sample_db,"amateur-radio","false")
    assert snapshot(sample_db) == before


def test_database_constraints_and_default_for_raw_catalog_insert(sample_db):
    with closing(database.connect(sample_db)) as db, db:
        db.execute("INSERT INTO program VALUES ('other','Other')")
        assert scope.program_scope(db,"other") == scope.ProgramScope("other",False)
        for statement in (
            "UPDATE program_scope_policy SET multi_qualification=2",
            "UPDATE active_program_preference SET program_code='unknown'",
            "INSERT INTO active_program_preference VALUES (2,'other')",
        ):
            with pytest.raises(sqlite3.IntegrityError):
                db.execute(statement)
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_active_preference_is_database_local(sample_db,tmp_path):
    other = tmp_path/"other.db"
    database.migrate(other)
    scope.create_program(sample_db,"security","Security",QUALS)
    scope.select_program(sample_db,"security")
    assert read(other) == scope.ProgramScope("amateur-radio",True)


def test_upgrade_from_schema24_preserves_source_and_learner_history(tmp_path,monkeypatch):
    from ham_lme.pool_ingest import Assignment, QuestionRecord, SourceRevision, install_revision
    path = tmp_path/"old.db"
    monkeypatch.setattr(database,"MIGRATIONS",database.MIGRATIONS[:25])
    with monkeypatch.context() as patch:
        patch.setattr(database,"MIGRATIONS",database.MIGRATIONS[:24])
        seed(path)
        with closing(database.connect(path)) as db, db:
            db.execute("INSERT INTO program VALUES ('security','Security')")
            db.execute("INSERT INTO qualification VALUES ('security','A','Advanced',0)")
        q = QuestionRecord("q1","1","Question?",(("A","one"),("B","two"),("C","three"),("D","four")),"A","page 1")
        install_revision(path,SourceRevision("provider","1","fixture",(q,),
                         effective_from="2026-01-01"),b"fixture",
                         assignments=(Assignment("security","A"),))
        questions = select_questions(path,2,"T",synthetic=True,seed=7,as_of="2026-12-10")
        sid = create_session(path,questions,adaptive=True)
        pos,shown = next_question(path,sid)
        answer = next(l for l,c in zip("ABCD",shown.choices) if c[0]==shown.correct_choice)
        assert submit(path,sid,pos,answer+"C",1.0).correct
        before = snapshot(path)
    assert database.migrate(path)==[25]
    assert database.migrate(path)==[]
    assert snapshot(path,before)==before
    backup, = tmp_path.glob("old.db.schema-24-*.bak")
    assert snapshot(backup)==before
    with closing(database.connect(path)) as db:
        assert scope.active_scope(db)==scope.ProgramScope("amateur-radio",True)
        assert scope.program_scope(db,"security")==scope.ProgramScope("security",False)
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    assert next_question(path,sid) is not None
    assert select_questions(path,2,"T",synthetic=True,seed=7,as_of="2026-12-10")==questions
