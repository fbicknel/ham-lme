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
