from io import StringIO
from ham_lme.demo import demonstrate
from ham_lme import cli


def test_demo_walkthrough():
    stream = StringIO()
    assert demonstrate(stream) == "mastered"
    output = stream.getvalue()
    assert "miss" in output
    assert "reinforcing" in output
    assert "Outcome: mastered" in output
    assert "Simulated + 0 days: 0/5" in output
    assert "Simulated + 7 days: 5/5" in output


def test_demo_does_not_touch_selected_database(tmp_path,capsys):
    path = tmp_path/"untouched.db"
    cli.main(["--db",str(path),"demo"])
    assert not path.exists()
    assert "Five-question demonstration" in capsys.readouterr().out
