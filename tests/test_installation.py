from importlib.resources import files
from ham_lme.config import Config, initialize_config, load_config
from ham_lme.cli import main
import pytest

def test_install_config(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    path = tmp_path / "ham-lme/config.yaml"
    assert initialize_config()
    assert path.read_text() == files("ham_lme").joinpath("config.example.yaml").read_text()
    assert load_config() == Config()
    path.write_text("mastery:\n  outstanding_percent: 75\n")
    assert not initialize_config()
    with pytest.warns(FutureWarning, match='deprecated'):
        assert load_config() == Config()

def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.startswith("ham-lme ")
