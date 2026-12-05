import pytest
from ham_lme.simulation import simulate
from ham_lme.cli import main


def test_reproducible_simulation():
    args = dict(days=12, population=20, daily=4, seed=7)
    result = simulate(**args)
    assert result == simulate(**args)
    assert result["reviews"] == 48
    assert 0 <= result["qualifying"] <= 48
    assert result["due_selected"] <= result["due_opportunities"]
    assert result["min_reviews"] <= result["max_reviews"]


def test_full_population():
    result = simulate(days=3, population=5, daily=5)
    assert result["never_reviewed"] == 0
    assert result["min_reviews"] == result["max_reviews"] == 3


def test_invalid_population():
    with pytest.raises(ValueError):
        simulate(population=2, daily=3)


def test_cli_does_not_create_database(tmp_path, capsys):
    path = tmp_path / "absent.db"
    main(["--db", str(path), "simulate", "--days", "2", "--population", "5",
          "--daily", "2", "--strategy", "uniform"])
    assert not path.exists()
    assert '"reviews": 4' in capsys.readouterr().out
