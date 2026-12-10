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
    monkeypatch.setattr(database, "MIGRATIONS", database.MIGRATIONS[:23])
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


def test_scoped_selection_distinct_union_and_no_double_weight(shared_db):
    from ham_lme.engine import select_scoped_ids
    path, _, _, shared, only_ase, only_esa = shared_db
    result = select_scoped_ids(path,None,"aaa",["ASE","ESA"],as_of=DAY,seed=42,
                               shuffle_questions=False)
    assert result.question_ids == (shared,only_ase,only_esa)
    assert result.telemetry["memberships"] == {
        "ASE":[shared,only_ase],"ESA":[shared,only_esa]}
    assert result.telemetry["eligible"] == [[qid,1.0] for qid in result.question_ids]
    for seed_value in range(12):
        one = select_scoped_ids(path,1,"aaa",["ASE","ESA"],as_of=DAY,seed=seed_value)
        repeated = select_scoped_ids(path,1,"aaa",["ESA","ASE","ASE"],as_of=DAY,seed=seed_value)
        assert one.question_ids == repeated.question_ids
    assert set(select_scoped_ids(path,None,"aaa",["ESA"],as_of=DAY).question_ids) == {shared,only_esa}


def _legacy_fixture_snapshot(qid):
    # Four-choice test fixture for exercising the existing evidence writer.
    # This is not a generalized session creation API.
    from ham_lme.engine import Question
    return Question(qid,"shared","ASE","2026","Identical wording is not identity",
                    tuple((c,c) for c in "ABCD"),"A",None)


@pytest.mark.parametrize("correct_position", range(4), ids=list("ABCD"))
def test_scoped_focus_uses_shared_mastery_and_due_evidence(shared_db, monkeypatch, correct_position):
    from datetime import datetime, timezone
    from ham_lme.engine import select_scoped_ids
    from ham_lme import scheduler
    path, _, _, shared, only_ase, only_esa = shared_db
    # Exercise every possible displayed answer position deterministically.
    # The scheduler sorts the source choices before invoking shuffle.
    def controlled_shuffle(choices):
        choices.insert(correct_position, choices.pop(0))
    monkeypatch.setattr(scheduler.random, "shuffle", controlled_shuffle)
    sid = create_session(path,[_legacy_fixture_snapshot(shared)],adaptive=True)
    pos,presented = next_question(path,sid)
    label = next(d for d,c in zip("ABCD",presented.choices)
                 if c[0] == presented.correct_choice)
    assert label == "ABCD"[correct_position]
    assert submit(path,sid,pos,label+"C",1.0).correct
    with closing(database.connect(path)) as db, db:
        assert db.execute("SELECT status FROM question_mastery WHERE question_id=?",
                          (shared,)).fetchone()[0] == "mastered"
        db.execute("INSERT INTO question_mastery VALUES (?,'reinforcing',0)", (only_esa,))
        db.execute("UPDATE attempt SET answered_at=? WHERE session_id=?",
                   ("2026-12-09 12:00:00", sid))
    future = datetime(2026,12,12,12,tzinfo=timezone.utc)
    result = select_scoped_ids(path,None,"aaa",["ESA"],as_of=DAY,seed=4,
                               retention_at=future,weak=True,due=True)
    assert set(result.question_ids) == {shared,only_esa}
    assert set(dict(result.telemetry["eligible"])) == {shared,only_esa}
    assert dict(result.telemetry["eligible"])[shared] > 1
    assert select_scoped_ids(path,None,"aaa",["ESA"],as_of=DAY,
                             retention_at=future,weak=True).question_ids == (only_esa,)


def test_scoped_unseen_and_coverage_first_respect_shared_allocation(shared_db):
    from ham_lme.engine import select_scoped_ids
    path, _, _, shared, only_ase, only_esa = shared_db
    create_session(path,[_legacy_fixture_snapshot(shared)])
    assert select_scoped_ids(path,None,"aaa",["ESA"],as_of=DAY,unseen=True).question_ids == (only_esa,)
    selected = select_scoped_ids(path,1,"aaa",["ESA"],as_of=DAY,coverage_first=True,seed=1)
    assert selected.question_ids == (only_esa,)
    assert selected.telemetry["priority"] == [only_esa]


def test_scoped_coverage_counts_shared_evidence_in_both_not_twice_in_total(shared_db):
    from ham_lme.coverage import scoped_coverage_report
    path, _, _, shared, only_ase, only_esa = shared_db
    sid = create_session(path,[_legacy_fixture_snapshot(shared)])
    report = scoped_coverage_report(path,"aaa",["ASE","ESA"],as_of=DAY)
    assert (report["population"],report["allocated"],report["answered"]) == (3,1,0)
    pos,_ = next_question(path,sid)
    submit(path,sid,pos,"AC",1.0)
    before = path.read_bytes()
    report = scoped_coverage_report(path,"aaa",["ASE","ESA"],as_of=DAY)
    assert (report["population"],report["allocated"],report["answered"]) == (3,1,1)
    assert report["coverage"] == 1/3
    for row in report["qualifications"].values():
        assert (row["population"],row["allocated"],row["answered"],row["coverage"]) == (2,1,1,0.5)
    assert [r["qualifications"] for r in report["questions"] if r["revision_id"]==shared] == [["ASE","ESA"]]
    assert path.read_bytes() == before


def test_scoped_selection_invalid_empty_and_expired(shared_db):
    from ham_lme.coverage import scoped_coverage_report
    from ham_lme.engine import select_scoped_ids
    from ham_lme.retention_selection import NoEligibleQuestions
    path,*_ = shared_db
    with pytest.raises(ValueError,match="only 3 available"):
        select_scoped_ids(path,4,"aaa",["ASE","ESA"],as_of=DAY)
    with pytest.raises(ValueError,match="positive"):
        select_scoped_ids(path,0,"aaa",["ASE"],as_of=DAY)
    with pytest.raises(ValueError,match="Coverage-first"):
        select_scoped_ids(path,1,"aaa",["ASE"],as_of=DAY,weak=True,coverage_first=True)
    with pytest.raises(NoEligibleQuestions):
        select_scoped_ids(path,1,"aaa",["ASE"],as_of=DAY,weak=True)
    assert select_scoped_ids(path,None,"aaa",["ASE"],as_of="2030-01-01").question_ids == ()
    report = scoped_coverage_report(path,"aaa",["ASE"],as_of="2030-01-01")
    assert report["coverage"] is None and report["qualifications"]["ASE"]["population"] == 0


@pytest.mark.parametrize("mode", ["uniform","weighted","coverage-first","unseen","weak"])
def test_scoped_radio_selection_matches_legacy_policy(sample_db, mode):
    from datetime import datetime, timezone
    from ham_lme.engine import select_scoped_ids
    from ham_lme.coverage import coverage_report, scoped_coverage_report
    population = select_questions(sample_db,None,"T",synthetic=True,as_of=DAY)
    create_session(sample_db,population[:2])
    with closing(database.connect(sample_db)) as db, db:
        db.execute("INSERT INTO question_mastery VALUES (?,'reinforcing',0)", (population[0].id,))
    options = {
        "uniform":{},
        "weighted":{"retention_at":datetime(2026,12,9,tzinfo=timezone.utc)},
        "coverage-first":{"coverage_first":True},
        "unseen":{"unseen":True},
        "weak":{"weak":True},
    }[mode]
    legacy = select_questions(sample_db,3,"T",synthetic=True,as_of=DAY,seed=42,**options)
    scoped = select_scoped_ids(sample_db,3,"amateur-radio",["T"],synthetic=True,as_of=DAY,
                               seed=42,**options)
    assert scoped.question_ids == tuple(q.id for q in legacy)
    assert scoped.telemetry["eligible"] == legacy.telemetry["eligible"]
    assert scoped.telemetry["priority"] == legacy.telemetry["priority"]
    old = coverage_report(sample_db,["T"],synthetic=True,as_of=DAY)
    new = scoped_coverage_report(sample_db,"amateur-radio",["T"],synthetic=True,as_of=DAY)
    assert new["qualifications"]["T"] == old["classes"]["T"]
