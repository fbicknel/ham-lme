from ham_lme.paths import database_path, data_dir, cache_dir
from ham_lme.cli import main
from ham_lme.database import connect
from contextlib import closing

def test_persistent_paths(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "share"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    assert database_path() == tmp_path / "share/ham-lme/ham-lme.db"
    assert cache_dir() == tmp_path / "cache/ham-lme/pool-cache"
    main(["init"])
    assert database_path().is_file()
    other = tmp_path / "other"
    other.mkdir()
    monkeypatch.chdir(other)
    main(["sessions"])
    assert not (other / "data").exists()
    main(["--db", str(other / "explicit.db"), "init"])
    assert (other / "explicit.db").is_file()
    with closing(connect(database_path())) as db:
        assert db.execute("SELECT count(*) FROM exam_session").fetchone()[0] == 0
