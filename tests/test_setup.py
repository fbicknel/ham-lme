from ham_lme.cli import main
from ham_lme.database import connect
from contextlib import closing
import pytest

def test_setup_preserves_pending_candidate(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    db = tmp_path / "test.db"
    candidate = db.with_suffix(".db.candidate.json")
    candidate.write_text("pending")
    with pytest.raises(SystemExit) as exc:
        main(["--db", str(db), "setup", "--classes", "T"])
    assert exc.value.code == 2
    assert candidate.read_text() == "pending"
    assert db.exists()

def test_setup_invalid_classes_does_not_initialize(tmp_path):
    db = tmp_path / "test.db"
    with pytest.raises(SystemExit):
        main(["--db", str(db), "setup", "--classes", "T,T"])
    assert not db.exists()

def test_setup_missing_pool_and_retry(tmp_path, monkeypatch):
    import ham_lme.setup as setup
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    db = tmp_path / "test.db"
    calls = []
    def fake_pull(path, candidate, cache, **kwargs):
        calls.append(kwargs)
        raise ValueError("offline")
    monkeypatch.setattr(setup, "pull", fake_pull)
    for _ in range(2):
        with pytest.raises(SystemExit):
            main(["--db", str(db), "setup", "--classes", "G"])
    assert calls == [{"classes": ("G",), "install": True}] * 2
    with closing(connect(db)) as conn:
        assert conn.execute("SELECT count(*) FROM exam_session").fetchone()[0] == 0
