from ham_lme.config import load_config
from ham_lme.database import connect
from ham_lme.engine import select_questions
from ham_lme.session import create_session, submit
from contextlib import closing
import pytest


def test_idle_config(tmp_path):
    path = tmp_path / "config.yaml"
    assert load_config(path).idle_timeout_seconds == 120
    path.write_text("timing:\n  idle_timeout_seconds: 0\n")
    assert load_config(path).idle_timeout_seconds == 0
    path.write_text("timing:\n  idle_timeout_seconds: -1\n")
    with pytest.raises(ValueError):
        load_config(path)


def test_interrupted_attempt(sample_db):
    q = select_questions(sample_db, 1, "T", synthetic=True, seed=1)[0]
    sid = create_session(sample_db, [q])
    submit(sample_db, sid, 0, "AC", 120, timing_quality="interrupted")
    with closing(connect(sample_db)) as db:
        row = db.execute("SELECT elapsed_seconds,timing_quality FROM attempt WHERE session_id=?", (sid,)).fetchone()
        assert tuple(row) == (120, "interrupted")
