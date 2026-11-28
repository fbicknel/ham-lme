import sqlite3
from contextlib import closing
import pytest
from ham_lme.database import connect, migrate
from ham_lme.synthetic import seed

def test_migrations(tmp_path):
    path = tmp_path / "new.db"
    assert migrate(path) == [1, 2, 3]
    assert migrate(path) == []
    with closing(connect(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 3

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
