import sqlite3
from contextlib import closing
import pytest
from ham_lme.database import connect, migrate, MIGRATIONS
from ham_lme.synthetic import seed

def test_migrations(tmp_path):
    path = tmp_path / "new.db"
    assert migrate(path) == list(range(1,len(MIGRATIONS)+1))
    assert migrate(path) == []
    with closing(connect(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == len(MIGRATIONS)

def test_future_version(tmp_path):
    path = tmp_path / "new.db"
    with closing(connect(path)) as db:
        db.execute("PRAGMA user_version=999")
    with pytest.raises(ValueError):
        migrate(path)

def test_active_counts(sample_db):
    with closing(connect(sample_db)) as db:
        rows = db.execute("""
            SELECT license_class, count(*) FROM question JOIN pool ON pool.id=pool_id
            WHERE revision='fixture-2' AND withdrawn=0 GROUP BY license_class
        """).fetchall()
        assert [tuple(r) for r in rows] == [('E',10),('G',10),('T',10)]
        assert db.execute("SELECT count(*) FROM question").fetchone()[0] == 36
        assert db.execute("SELECT count(*) FROM choice").fetchone()[0] == 144
        assert not db.execute("PRAGMA foreign_key_check").fetchall()

def test_seed_refuses_existing_data(sample_db):
    with pytest.raises(ValueError):
        seed(sample_db)

def test_duplicate_question(sample_db):
    with closing(connect(sample_db)) as db:
        with pytest.raises(sqlite3.IntegrityError), db:
            db.execute("""INSERT INTO question(pool_id,official_id,wording,correct_choice)
                SELECT pool_id,official_id,wording,correct_choice FROM question LIMIT 1""")

def test_correct_choice_required(sample_db):
    with closing(connect(sample_db)) as db:
        with pytest.raises(sqlite3.IntegrityError), db:
            db.execute("DELETE FROM choice WHERE (question_id,letter) IN (SELECT id,correct_choice FROM question)")

def test_special_fixtures(sample_db):
    with closing(connect(sample_db)) as db:
        assert db.execute("SELECT count(*) FROM question WHERE shuffle_safe=0").fetchone()[0] == 3
        assert db.execute("SELECT count(*) FROM question WHERE figure IS NOT NULL").fetchone()[0] == 3
        assert db.execute("SELECT count(*) FROM question_topic").fetchone()[0] == 72


def test_upgrade_v3(tmp_path, monkeypatch):
    import ham_lme.database as database
    path = tmp_path / "legacy.db"
    migrations = database.MIGRATIONS
    with monkeypatch.context() as patch:
        patch.setattr(database, "MIGRATIONS", migrations[:3])
        assert migrate(path) == [1, 2, 3]
        seed(path)
    with closing(connect(path)) as db, db:
        ids = [r[0] for r in db.execute("SELECT id FROM question ORDER BY id LIMIT 4")]
        for sid in (1, 2):
            db.execute("INSERT INTO exam_session(id) VALUES (?)", (sid,))
        for sid, pos, qid, correct, confidence in [
            (1, 0, ids[0], 1, "R"),
            (1, 1, ids[1], 0, "C"),
            (2, 0, ids[1], 1, "C"),
            (1, 2, ids[2], 1, "E"),
        ]:
            db.execute("INSERT INTO exam_question VALUES (?,?,?,?)",
                       (sid, pos, qid, '{"snapshot":true}'))
            db.execute("""INSERT INTO attempt VALUES
                (?,?,?,?,?,?,?,?)""",
                (sid, pos, "B", "A", confidence, correct, 2.5, "2026-01-01"))
        before = [tuple(r) for r in db.execute("SELECT * FROM attempt ORDER BY session_id,position")]
        snapshots = [tuple(r) for r in db.execute("SELECT * FROM exam_question ORDER BY session_id,position")]
    assert migrate(path) == list(range(4,len(MIGRATIONS)+1))
    assert migrate(path) == []
    with closing(connect(path)) as db, db:
        assert [tuple(r) for r in db.execute("SELECT * FROM attempt ORDER BY session_id,position")] == [(*row, "unknown") for row in before]
        assert [tuple(r) for r in db.execute("SELECT * FROM exam_question ORDER BY session_id,position")] == snapshots
        assert [tuple(r) for r in db.execute("SELECT * FROM question_mastery ORDER BY question_id")] == [
            (ids[0], "mastered", 4), (ids[1], "reinforcing", 0), (ids[2], "reinforcing", 0)]
        db.execute("INSERT INTO exam_question VALUES (1,3,?,?)", (ids[0], "{}"))
        db.execute("INSERT INTO attempt(session_id,position,displayed_choice,original_choice,confidence,correct,elapsed_seconds,answered_at) VALUES (1,3,'A','A','C',1,1,'2026-01-02')")
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_migration_backup_and_atomic_failure(sample_db, monkeypatch):
    import ham_lme.database as database
    original = database.MIGRATIONS
    with closing(connect(sample_db)) as db:
        count = db.execute("SELECT count(*) FROM question").fetchone()[0]
    monkeypatch.setattr(database, "MIGRATIONS", original + (
        "CREATE TABLE migration_probe (id INTEGER);",
        "INVALID SQL;",
    ))
    with pytest.raises(sqlite3.Error):
        migrate(sample_db)
    backups = list(sample_db.parent.glob(sample_db.name + ".schema-*.bak"))
    assert len(backups) == 1
    with closing(connect(backups[0])) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == len(original)
        assert db.execute("SELECT count(*) FROM question").fetchone()[0] == count
    with closing(connect(sample_db)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == len(original)
        assert not db.execute("SELECT name FROM sqlite_master WHERE name='migration_probe'").fetchall()


def test_backup_failure_blocks_migration(sample_db, monkeypatch):
    import ham_lme.database as database
    original = database.MIGRATIONS
    monkeypatch.setattr(database, "MIGRATIONS", original + ("CREATE TABLE probe(id INTEGER);",))
    def fail(*args):
        raise OSError("backup failed")
    monkeypatch.setattr(database, "_backup_before_migration", fail)
    with pytest.raises(OSError, match="backup failed"):
        migrate(sample_db)
    with closing(connect(sample_db)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == len(original)
