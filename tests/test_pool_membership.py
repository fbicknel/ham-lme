"""Schema 23 and source-established shared membership regressions."""
from contextlib import closing
import sqlite3

import pytest

from ham_lme import catalog, database
from ham_lme.engine import select_questions
from ham_lme.session import create_session, next_question, submit
from ham_lme.synthetic import seed


DAY = "2026-12-09"


def add_pool(db, qualification, *, program="aaa", revision="2026", start="2026-01-01",
             end="2026-12-31", synthetic=0):
    return db.execute("""
        INSERT INTO pool(program_code,generic_qualification,revision,effective_from,effective_to,source,synthetic)
        VALUES (?,?,?,?,?,'original fixture',?)
    """, (program,qualification,revision,start,end,synthetic)).lastrowid


def add_question(db, pool_id, key, revision="1", *, withdrawn=0):
    qid = db.execute("""
        INSERT INTO question(pool_id,official_id,wording,correct_choice,withdrawn)
        VALUES (?,?,'Identical wording is not identity','A',?)
    """, (pool_id,key,withdrawn)).lastrowid
    db.executemany("INSERT INTO choice VALUES (?,?,?)",
                   [(qid,c,c) for c in "ABCD"])
    program, synthetic = db.execute(
        "SELECT program_code,synthetic FROM pool WHERE id=?", (pool_id,)).fetchone()
    db.execute("INSERT INTO question_source_identity VALUES (?,?,?,?,?,?)",
               (qid,program,synthetic,"fixture-provider",key,revision))
    return qid


@pytest.fixture
def shared_db(sample_db):
    with closing(database.connect(sample_db)) as db, db:
        for program in ("aaa","other"):
            db.execute("INSERT INTO program VALUES (?,?)", (program,program))
            for qualification in ("ASE","ESA","T"):
                db.execute("INSERT INTO qualification VALUES (?,?,?,0)",
                           (program,qualification,qualification))
        ase = add_pool(db,"ASE")
        esa = add_pool(db,"ESA")
        shared = add_question(db,ase,"shared")
        only_ase = add_question(db,ase,"ase-only")
        only_esa = add_question(db,esa,"esa-only")
        db.execute("INSERT INTO shared_pool_question VALUES (?,?,'provider explicit listing')",
                   (esa,shared))
    return sample_db, ase, esa, shared, only_ase, only_esa


def test_shared_scope_union(shared_db):
    path, ase, esa, shared, only_ase, only_esa = shared_db
    with closing(database.connect(path)) as db:
        assert catalog.pool_scope(db,ase) == catalog.PoolScope("aaa","ASE")
        assert catalog.pool_scope(db,esa) == catalog.PoolScope("aaa","ESA")
        assert catalog.eligible_memberships(db,"aaa",["ASE","ESA"],as_of=DAY) == {
            "ASE":(shared,only_ase), "ESA":(shared,only_esa)}
        assert catalog.eligible_question_ids(db,"aaa",["ASE","ESA","ASE"],as_of=DAY) == (
            shared,only_ase,only_esa)
        assert catalog.eligible_question_ids(db,"aaa",["ESA"],as_of=DAY) == (shared,only_esa)
        assert catalog.eligible_question_ids(db,"aaa",["ASE","ESA"],as_of=DAY,synthetic=True) == ()
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_radio_scope_isolated_from_same_named_qualification(shared_db):
    path, *_ = shared_db
    with closing(database.connect(path)) as db, db:
        pool = add_pool(db,"T",synthetic=1)
        qid = add_question(db,pool,"nonradio-T")
        assert catalog.eligible_question_ids(db,"aaa",["T"],as_of=DAY,synthetic=True) == (qid,)
        expected = catalog.eligible_question_ids(db,"amateur-radio",["T"],as_of=DAY,synthetic=True)
        assert len(expected) == 10
        assert qid not in expected
    assert {q.id for q in select_questions(path, None, "T", synthetic=True, as_of=DAY)} == set(expected)


def test_shared_membership_follows_destination_revision_not_owner_dates(shared_db):
    path, ase, esa, shared, only_ase, only_esa = shared_db
    with closing(database.connect(path)) as db, db:
        new_ase = add_pool(db,"ASE",revision="2027",start="2027-01-01",end="2027-12-31")
        revised = add_question(db,new_ase,"shared",revision="2")
        new_esa = add_pool(db,"ESA",revision="2027",start="2027-01-01",end="2027-12-31")
        db.execute("INSERT INTO shared_pool_question VALUES (?,?,'provider retained version 1')",
                   (new_esa,shared))
        assert catalog.eligible_memberships(db,"aaa",["ASE","ESA"],as_of="2027-02-01") == {
            "ASE":(revised,), "ESA":(shared,)}
        assert catalog.eligible_question_ids(db,"aaa",["ESA"],as_of=DAY) == (shared,only_esa)


def test_latest_effective_pool_and_withdrawal(shared_db):
    path, _, esa, shared, _, only_esa = shared_db
    with closing(database.connect(path)) as db, db:
        new_esa = add_pool(db,"ESA",revision="errata",start="2026-12-01")
        active = add_question(db,new_esa,"replacement")
        add_question(db,new_esa,"withdrawn",withdrawn=1)
        assert catalog.eligible_question_ids(db,"aaa",["ESA"],as_of="2026-11-30") == (shared,only_esa)
        assert catalog.eligible_question_ids(db,"aaa",["ESA"],as_of=DAY) == (active,)


@pytest.mark.parametrize("kind", ["cross-program","synthetic","own-pool","duplicate","no-source","withdrawn"])
def test_invalid_shared_membership(shared_db, kind):
    path, ase, esa, shared, *_ = shared_db
    with closing(database.connect(path)) as db:
        with db:
            target = esa
            qid = shared
            if kind == "cross-program":
                target = add_pool(db,"ASE",program="other")
            elif kind == "synthetic":
                target = add_pool(db,"ESA",synthetic=1)
            elif kind == "own-pool":
                target = ase
            elif kind == "no-source":
                qid = db.execute("""INSERT INTO question(pool_id,official_id,wording,correct_choice)
                                    VALUES (?,'no-id','Fixture','A')""", (ase,)).lastrowid
                db.execute("INSERT INTO choice VALUES (?,'A','A')", (qid,))
                assert qid not in catalog.eligible_question_ids(db,"aaa",["ASE"],as_of=DAY)
            elif kind == "withdrawn":
                qid = add_question(db,ase,"withdrawn",withdrawn=1)
        with pytest.raises(sqlite3.IntegrityError), db:
            db.execute("INSERT INTO shared_pool_question VALUES (?,?,'fixture')",(target,qid))


def test_provider_revision_identity_conflict_and_namespace(shared_db):
    path, ase, esa, shared, *_ = shared_db
    with closing(database.connect(path)) as db:
        with pytest.raises(sqlite3.IntegrityError), db:
            add_question(db,esa,"shared")
        with db:
            other = add_pool(db,"ASE",program="other")
            distinct = add_question(db,other,"shared")
            assert distinct != shared
            assert add_question(db,esa,"shared",revision="2") != shared
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_shared_question_has_one_evidence_key(shared_db):
    path, ase, esa, shared, *_ = shared_db
    with closing(database.connect(path)) as db, db:
        db.execute("INSERT INTO question_mastery(question_id,status,level) VALUES (?,'mastered',4)", (shared,))
        rows = db.execute("""
            SELECT p.qualification_code,m.status
            FROM pool_question_membership x JOIN pool p ON p.id=x.pool_id
            JOIN question_mastery m ON m.question_id=x.question_id
            WHERE x.question_id=? ORDER BY p.qualification_code
        """, (shared,)).fetchall()
        assert [tuple(r) for r in rows] == [("ASE","mastered"),("ESA","mastered")]


def test_scope_validation(shared_db):
    path, *_ = shared_db
    with closing(database.connect(path)) as db:
        for program,codes in [("aaa",[]),("absent",["ASE"]),("aaa",["G"])]:
            with pytest.raises(ValueError):
                catalog.eligible_question_ids(db,program,codes,as_of=DAY)
        with pytest.raises(ValueError):
            catalog.eligible_question_ids(db,"aaa",["ASE"],as_of="invalid")


def test_schema22_upgrade_preserves_all_prior_data(tmp_path, monkeypatch):
    path = tmp_path / "legacy.db"
    with monkeypatch.context() as patch:
        patch.setattr(database,"MIGRATIONS",database.MIGRATIONS[:22])
        seed(path)
    questions = select_questions(path,2,"T",synthetic=True,seed=7)
    sid = create_session(path,questions,adaptive=True,name="Preserved")
    pos,q = next_question(path,sid)
    label = next(d for d,c in zip("ABCD",q.choices) if c[0]==q.correct_choice)
    submit(path,sid,pos,label+"C",2.5)
    def snapshot(db,tables):
        result = {}
        for name in tables:
            # Table names come solely from the trusted test database schema.
            columns = ("id,license_class,revision,effective_from,effective_to,source,synthetic"
                       if name=="pool" else "*")
            result[name] = [tuple(row) for row in db.execute(
                'SELECT '+columns+' FROM "'+name+'" ORDER BY rowid')]
        return result
    with closing(database.connect(path)) as db:
        tables = [r[0] for r in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        before = snapshot(db,tables)
    assert database.migrate(path)==[23]
    assert database.migrate(path)==[]
    backup, = tmp_path.glob("legacy.db.schema-22-*.bak")
    with closing(database.connect(backup)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0]==22
        assert snapshot(db,tables)==before
    with closing(database.connect(path)) as db:
        assert snapshot(db,tables)==before
        assert db.execute("PRAGMA foreign_keys").fetchone()[0]==1
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    assert next_question(path,sid) is not None
    assert select_questions(path,2,"T",synthetic=True,seed=7)==questions


def test_rebuild_foreign_key_failure_is_atomic(tmp_path, monkeypatch):
    path = tmp_path / "legacy.db"
    with monkeypatch.context() as patch:
        patch.setattr(database,"MIGRATIONS",database.MIGRATIONS[:22])
        seed(path)
    original = database.MIGRATIONS
    monkeypatch.setattr(database,"MIGRATIONS",original+(
        "UPDATE question SET pool_id=-1 WHERE id=1;",))
    with pytest.raises(sqlite3.IntegrityError,match="Foreign key check"):
        database.migrate(path)
    with closing(database.connect(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0]==22
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert not db.execute("SELECT name FROM sqlite_master WHERE name='shared_pool_question'").fetchall()
