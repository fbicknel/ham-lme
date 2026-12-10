from contextlib import closing
import sqlite3

import pytest

from ham_lme import catalog, database
from ham_lme.engine import select_questions
from ham_lme.session import create_session, next_question, submit
from ham_lme.synthetic import seed


def test_builtin_catalog_and_legacy_scope(sample_db):
    with closing(database.connect(sample_db)) as db:
        assert catalog.programs(db) == [catalog.Program("amateur-radio", "Amateur radio")]
        assert [q.code for q in catalog.qualifications(db, "amateur-radio")] == ["T","G","E"]
        assert catalog.subjects(db, "amateur-radio") == []
        for pool_id, cls in db.execute("SELECT id,license_class FROM pool"):
            assert catalog.pool_scope(db, pool_id) == catalog.PoolScope("amateur-radio", cls)
        with pytest.raises(ValueError, match="Unknown pool"):
            catalog.pool_scope(db, -1)
        # Newly inserted radio revisions are projected automatically.
        with db:
            pid = db.execute("""INSERT INTO pool(license_class,revision,effective_from,effective_to,source,synthetic)
                             VALUES ('T','new','2100-01-01','2100-12-31','fixture',1)""").lastrowid
        assert catalog.pool_scope(db, pid).qualification_code == "T"


def test_program_namespaces_and_independent_subject_hierarchy(sample_db):
    with closing(database.connect(sample_db)) as db, db:
        for program in ("security", "mathematics"):
            db.execute("INSERT INTO program VALUES (?,?)", (program, program.title()))
            db.execute("INSERT INTO qualification VALUES (?, 'T', 'Foundation', 0)", (program,))
            db.execute("INSERT INTO subject VALUES (?, 'root', 'Shared label', NULL, 0)", (program,))
            for depth in range(1, 15):
                parent = "root" if depth == 1 else str(depth-1)
                db.execute("INSERT INTO subject VALUES (?, ?, ?, ?, 0)",
                           (program,str(depth),"Shared label",parent))
        assert [p.code for p in catalog.programs(db)] == ["amateur-radio","mathematics","security"]
        assert catalog.qualifications(db, "security") == [
            catalog.Qualification("security","T","Foundation",0)]
        assert catalog.subjects(db, "security", "13") == [
            catalog.Subject("security","14","Shared label","13",0)]
        assert catalog.subjects(db, "mathematics", "14") == []
        assert catalog.qualifications(db, "amateur-radio")[0].label == "Technician"


@pytest.mark.parametrize("sql", [
    "INSERT INTO qualification VALUES ('absent','T','Invalid',0)",
    "INSERT INTO qualification VALUES ('amateur-radio','T','Duplicate',0)",
    "INSERT INTO subject VALUES ('amateur-radio','foreign','Invalid','foreign-root',0)",
    "INSERT INTO subject VALUES ('amateur-radio','self','Invalid','self',0)",
    "INSERT INTO subject VALUES ('amateur-radio','a','A','b',0),('amateur-radio','b','B','a',0)",
    "UPDATE subject SET parent_code='child' WHERE program_code='amateur-radio' AND code='root'",
    "UPDATE subject SET program_code='other' WHERE program_code='amateur-radio' AND code='child'",
])
def test_catalog_integrity(sample_db, sql):
    with closing(database.connect(sample_db)) as db:
        with db:
            db.execute("INSERT INTO program VALUES ('other','Other')")
            db.execute("INSERT INTO subject VALUES ('other','foreign-root','Root',NULL,0)")
            db.execute("INSERT INTO subject VALUES ('amateur-radio','root','Root',NULL,0)")
            db.execute("INSERT INTO subject VALUES ('amateur-radio','child','Child','root',0)")
        with pytest.raises(sqlite3.IntegrityError), db:
            db.execute(sql)
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_schema21_upgrade_preserves_all_existing_rows(tmp_path, monkeypatch):
    path = tmp_path / "legacy.db"
    migrations = database.MIGRATIONS[:22]
    monkeypatch.setattr(database, "MIGRATIONS", migrations)
    with monkeypatch.context() as patch:
        patch.setattr(database, "MIGRATIONS", migrations[:21])
        seed(path)
    # Real retained adaptive session, including a persisted answer and mastery evidence.
    questions = select_questions(path, 2, "T", synthetic=True, seed=7)
    sid = create_session(path, questions, adaptive=True, name="Preserved",
                         presentation_options={"instant":True})
    position, presented = next_question(path, sid)
    label = next(d for d,c in zip("ABCD",presented.choices)
                 if c[0] == presented.correct_choice)
    submit(path, sid, position, label+"C", 2.5)
    def snapshot(db, tables):
        return {name: [tuple(row) for row in db.execute('SELECT * FROM "'+name+'" ORDER BY rowid')]
                for name in tables}
    with closing(database.connect(path)) as db:
        tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        before = snapshot(db, tables)
    assert database.migrate(path) == [22]
    assert database.migrate(path) == []
    backups = list(tmp_path.glob("legacy.db.schema-21-*.bak"))
    assert len(backups) == 1
    with closing(database.connect(backups[0])) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 21
        assert snapshot(db, tables) == before
    with closing(database.connect(path)) as db:
        assert snapshot(db, tables) == before
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert db.execute("SELECT count(*) FROM legacy_pool_scope").fetchone()[0] == len(before["pool"])
    assert next_question(path,sid) is not None
    assert select_questions(path, 2, "T", synthetic=True, seed=7) == questions
