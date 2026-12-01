import json
import pytest
from ham_lme.cli import main
from ham_lme.database import migrate

def test_local_commands(tmp_path, capsys):
    db = tmp_path/"test.db"
    migrate(db)
    prefix = ["--db",str(db),"pool"]
    for cmd in ("status","history","validate","discard"):
        main(prefix+[cmd,"--json"])
        result = json.loads(capsys.readouterr().out)
        assert isinstance(result,dict)
    with pytest.raises(SystemExit):
        main(prefix+["review"])
    with pytest.raises(SystemExit):
        main(prefix+["pull","--dry-run","--commit"])

def test_pull_dispatch(tmp_path, monkeypatch, capsys):
    db = tmp_path/"test.db"
    migrate(db)
    calls = []
    def fake(*args, **kwargs):
        calls.append((args,kwargs))
        return {"ok":True}
    monkeypatch.setattr("ham_lme.pool_cli.pull",fake)
    main(["--db",str(db),"pool","pull","--force","--classes","T,G","--commit","--json"])
    assert calls[0][1] == dict(classes=["T","G"],force=True,install=True)
    assert json.loads(capsys.readouterr().out) == {"ok":True}


def test_human_default(tmp_path, capsys):
    db = tmp_path/"test.db"
    migrate(db)
    main(["--db",str(db),"pool","validate"])
    assert capsys.readouterr().out == "Integrity: ok\nFigure checksums: ok\n"
    main(["--db",str(db),"list","--json"])
    assert json.loads(capsys.readouterr().out) == []
