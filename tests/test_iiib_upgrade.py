"""Upgrade a populated v1.4.2 schema in one operation, including learner history."""
from contextlib import closing
from dataclasses import replace
import sqlite3

import pytest

from ham_lme import catalog, database, examination_results, session, synthetic
from ham_lme.engine import select_questions
from ham_lme.instruction import save_revision

LEGACY = 21


def answer(path, sid, *, correct=True):
    position, question = session.next_question(path, sid)
    label = next(letter for letter, choice in zip("ABCD", question.choices)
                 if (choice[0] == question.correct_choice) == correct)
    session.submit(path, sid, position, label + "C", 1.25)


def evidence(path, version):
    with closing(database.connect(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == version
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        queries = (
            "SELECT id,license_class,revision,effective_from,effective_to,source,synthetic FROM pool ORDER BY id",
            "SELECT * FROM question ORDER BY id",
            "SELECT * FROM choice ORDER BY question_id,letter",
            "SELECT * FROM exam_session ORDER BY id",
            "SELECT * FROM exam_question ORDER BY session_id,position",
            "SELECT rowid,* FROM attempt ORDER BY rowid",
            "SELECT * FROM adaptive_exam ORDER BY rowid",
            "SELECT * FROM adaptive_candidate ORDER BY rowid",
            "SELECT * FROM mastery_event ORDER BY rowid",
            "SELECT * FROM mastery_policy ORDER BY rowid",
            "SELECT * FROM instructional_revision ORDER BY rowid",
            "SELECT * FROM instructional_question ORDER BY rowid",
            "SELECT * FROM instructional_access ORDER BY rowid",
        )
        return {sql: [tuple(row) for row in db.execute(sql)] for sql in queries}


@pytest.fixture
def legacy(tmp_path, monkeypatch):
    path = tmp_path / "learning.db"
    with monkeypatch.context() as patch:
        patch.setattr(database, "MIGRATIONS", database.MIGRATIONS[:LEGACY])
        synthetic.seed(path)
    questions = select_questions(path, 5, "T", synthetic=True, seed=71,
                                 as_of="2026-12-10", shuffle_answers=False)
    first = questions[0]
    reversed_first = replace(first, choices=tuple(reversed(first.choices)))
    done = session.create_session(path, [first, reversed_first], name="Original")
    answer(path, done, correct=False)
    answer(path, done)
    save_revision(path, "Explanation", "Retained lesson", (first.id,),
                  provenance="Local", license="MIT")
    active = session.create_session(path, questions[1:], adaptive=True,
                                    shuffle_answers=False, name="Resume me",
                                    presentation_options={"instant": True})
    answer(path, active)
    assert session.next_question(path, active) is not None
    return path, done, active, first, reversed_first


@pytest.mark.parametrize("journal", ["delete", "wal"])
def test_direct_upgrade_and_resume(legacy, journal):
    path, done, active, first, reversed_first = legacy
    target = len(database.MIGRATIONS)
    pending = session.next_question(path, active)
    with closing(database.connect(path)) as writer:
        if journal == "wal":
            assert writer.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
            writer.execute("PRAGMA wal_autocheckpoint=0")
            # Keep a committed change in the WAL while SQLite creates the backup.
            with writer:
                writer.execute("UPDATE exam_session SET archived_at=CURRENT_TIMESTAMP WHERE id=?", (done,))
        else:
            assert writer.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
        before = evidence(path, LEGACY)
        assert database.migrate(path) == list(range(LEGACY + 1, target + 1))
    assert database.migrate(path) == []
    backup, = path.parent.glob("learning.db.schema-21-*.bak")
    assert evidence(backup, LEGACY) == before
    assert evidence(path, target) == before
    with closing(database.connect(path)) as db:
        for pid, code in db.execute("SELECT id,license_class FROM pool"):
            assert catalog.pool_scope(db, pid) == catalog.PoolScope("amateur-radio", code)
    report = examination_results.read(path, done)
    assert len(report.questions) == 1
    assert report.questions[0].outcome == "mixed"
    assert [p.question.choices for p in report.presentations] == [first.choices, reversed_first.choices]
    assert evidence(path, target) == before
    assert session.next_question(path, active) == pending
    checkpoint = session.session_checkpoint(path, active)
    answer(path, active)
    assert session.session_status(path, active)["answered"] == 2
    session.rollback_session(path, active, checkpoint)
    assert session.next_question(path, active) == pending
    assert session.load_attempts(path, active) == session.load_attempts(backup, active)
    assert examination_results.read(path, done) == report


def test_late_failure_restores_legacy_schema_then_retry(legacy, monkeypatch):
    path, done, active, *_ = legacy
    before = evidence(path, LEGACY)
    pending = session.next_question(path, active)
    migrations = database.MIGRATIONS
    with monkeypatch.context() as patch:
        patch.setattr(database, "MIGRATIONS", migrations + ("SELECT * FROM missing_upgrade_probe;",))
        with pytest.raises(sqlite3.OperationalError, match="missing_upgrade_probe"):
            database.migrate(path)
    assert evidence(path, LEGACY) == before
    with closing(database.connect(path)) as db:
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='program'").fetchone()
    assert database.migrate(path) == list(range(LEGACY + 1, len(migrations) + 1))
    assert evidence(path, len(migrations)) == before
    assert session.next_question(path, active) == pending
    assert examination_results.read(path, done).questions[0].outcome == "mixed"
    backups = list(path.parent.glob("learning.db.schema-21-*.bak"))
    assert len(backups) == 2
    assert all(evidence(backup, LEGACY) == before for backup in backups)
