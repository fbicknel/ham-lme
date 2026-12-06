from contextlib import closing
from dataclasses import replace
import sqlite3
import pytest
from ham_lme.database import connect, migrate
from ham_lme.pool_parser import ParsedPool, parse_block
from ham_lme.pool_install import install_pool

def test_install(tmp_path):
    path = tmp_path / "pool.db"
    migrate(path)
    q = parse_block(["T1A01 (B)", "Question?", "A. One", "B. Two", "C. Three", "D. Four"])
    w = parse_block(["T1A02 Question Deleted (section not renumbered)"])
    pool = ParsedPool("a"*64, "T", {"T1A":"Group"}, (q,w), {})
    meta = dict(revision="r1", effective_from="2026-07-01", effective_to="2030-06-30", source="official")
    pid = install_pool(path, pool, **meta)
    assert install_pool(path, pool, **meta) == pid
    with pytest.raises(ValueError):
        install_pool(path, pool, **dict(meta, revision="r2"))
    with pytest.raises(sqlite3.IntegrityError):
        install_pool(path, replace(pool, source_checksum="b"*64), **meta)
    pid2 = install_pool(path, replace(pool, source_checksum="b"*64), **dict(meta, revision="r2"))
    assert pid2 != pid
    with closing(connect(path)) as db:
        for table, count in [("pool",2),("question",2),("choice",8),
                             ("withdrawn_question",2),("pool_provenance",2),
                             ("question_provenance",2)]:
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == count
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_instructional_pool_installation_lifecycle(tmp_path):
    from ham_lme.instruction import save_revision, record_review, review_history
    from ham_lme.instruction_reconcile import pending_reviews, resolve_review
    path = tmp_path / "lifecycle.db"
    migrate(path)
    def install(revision, wording, official, start="2026-07-01"):
        q = parse_block([f"{official} (B)", wording, "A. One", "B. Two", "C. Three", "D. Four"])
        pool = ParsedPool(revision * 64, "T", {"T1A":"Group"}, (q,), {})
        return install_pool(path, pool, revision=revision, effective_from=start,
                            effective_to="2030-06-30", source="official")
    def question(pid):
        with closing(connect(path)) as db:
            return db.execute("SELECT id FROM question WHERE pool_id=?", (pid,)).fetchone()[0]
    first = install("a", "Original?", "T1A01")
    aid, rev = save_revision(path, "Lesson", "Explanation", [question(first)],
                             provenance="Local", license="Private")
    record_review(path, aid, rev, "approved", "Reviewer", "Checked")
    second = install("b", "Original?", "T1A02")
    third = install("c", "Changed?", "T1A02")
    pending = pending_reviews(path)
    assert len(pending) == 1
    assert pending[0]["old_question_id"] == question(second)
    assert pending[0]["new_question_id"] == question(third)
    with pytest.raises(ValueError, match="chronologically"):
        install("d", "Historical?", "T1A01", "2025-07-01")
    with closing(connect(path)) as db:
        assert db.execute("SELECT COUNT(*) FROM pool").fetchone()[0] == 3
        assert [r[0] for r in db.execute("SELECT question_id FROM instructional_question ORDER BY question_id")] == [question(first), question(second)]
    resolve_review(path, pending[0]["revision_id"], question(second), third,
                   target_question_id=question(third), reviewer="Reviewer", notes="Still relevant")
    assert pending_reviews(path) == []
    assert review_history(path, aid, rev)[0]["status"] == "approved"
    assert install("c", "Changed?", "T1A02") == third
    with closing(connect(path)) as db:
        assert db.execute("SELECT COUNT(*) FROM instructional_question").fetchone()[0] == 3
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
