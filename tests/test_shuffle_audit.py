from contextlib import closing
from dataclasses import replace
import pytest
from ham_lme.database import connect
from ham_lme.pool_parser import parse_block
from ham_lme.shuffle_audit import audit, shuffle_safe

@pytest.mark.parametrize("answer,safe", [
    ("All of the above", False), ("None of the above", False),
    ("Both A and C", False), ("All these choices are correct", True),
    ("Component A", True), ("1500 watts", True),
])
def test_classification(answer, safe):
    q = parse_block(["T1A01 (A)", "Which of the following is correct?",
                     "A. One", "B. Two", "C. Three", "D. "+answer])
    assert q.shuffle_safe is safe
    assert q.checksum == replace(q, shuffle_safe=not safe).checksum

def test_audit(sample_db):
    with closing(connect(sample_db)) as db, db:
        db.execute("UPDATE pool SET synthetic=0 WHERE license_class='T'")
        db.execute("UPDATE question SET shuffle_safe=0 WHERE pool_id IN (SELECT id FROM pool WHERE synthetic=0)")
        before = [tuple(r) for r in db.execute("SELECT * FROM question ORDER BY id")]
    preview = audit(sample_db)
    assert preview["change_count"] > 0
    with closing(connect(sample_db)) as db:
        assert [tuple(r) for r in db.execute("SELECT * FROM question ORDER BY id")] == before
    assert audit(sample_db, commit=True)["changes"] == preview["changes"]
    assert audit(sample_db)["change_count"] == 0
    with closing(connect(sample_db)) as db:
        after = [tuple(r) for r in db.execute("SELECT * FROM question ORDER BY id")]
        assert [r[:6]+r[7:] for r in after] == [r[:6]+r[7:] for r in before]
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []

@pytest.mark.parametrize("answer,safe", [
    ("Above the climber's head level", True),
    ("Height Above Average Terrain", True),
    ("Following single sideband amplitude modulation", True),
    ("Just below the MUF", True),
    ("Above the ground", True),
    ("Amateur bands above 50 MHz", True),
    ("Power level is below 0.1 watt", True),
    ("All of the above", False),
    ("None of the below", False),
    ("Both A and C", False),
    ("The preceding answers", False),
    ("All these choices are correct", True),
])
def test_technical_position_words(answer, safe):
    assert shuffle_safe("Which of the following is correct?",
                        [("A", answer)]) is safe
