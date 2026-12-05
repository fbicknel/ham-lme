from io import StringIO
import pytest
from ham_lme.simulation import validate, print_validation
from ham_lme.cli import main


def test_validation_workloads():
    report = validate(runs=2, days=4, population=25)
    assert report["passed"]
    assert not report["violations"]
    assert [w["daily"] for w in report["workloads"].values()] == [1, 2, 25]
    assert report == validate(runs=2, days=4, population=25)


def test_validation_invalid_population():
    with pytest.raises(ValueError):
        validate(population=3)


def test_validation_text():
    stream = StringIO()
    print_validation(validate(runs=1, days=2, population=5), stream)
    assert "PASS" in stream.getvalue()
    assert "Ample workload" in stream.getvalue()


def test_validation_cli(tmp_path, capsys):
    path = tmp_path / "absent.db"
    main(["--db", str(path), "simulate", "--validate", "--days", "2",
          "--population", "5", "--format", "text"])
    assert "PASS" in capsys.readouterr().out
    assert not path.exists()


def test_comparison_text_cli(tmp_path, capsys):
    main(["--db", str(tmp_path / "absent.db"), "simulate", "--runs", "2",
          "--days", "2", "--population", "5", "--daily", "2", "--format", "text",
          "--alternative-due-weight", "6"])
    assert "population_retention" in capsys.readouterr().out
