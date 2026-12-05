from dataclasses import replace
import json
import pytest
from ham_lme.simulation import compare
from ham_lme.retention_policy import RetentionPolicy
from ham_lme.cli import main


def test_paired_comparison():
    args = dict(runs=3, days=4, population=8, daily=2, seed=42)
    result = compare(**args, alternative=RetentionPolicy())
    assert result == compare(**args, alternative=RetentionPolicy())
    assert result["seeds"] == [42, 44, 46]
    assert result["scenarios"]["alternative"] == result["scenarios"]["weighted"]
    assert result["paired_differences"]["alternative_minus_weighted"]["qualifying_rate"]["mean"] == 0


def test_alternative_policy():
    policy = replace(RetentionPolicy(), due_weight=6)
    result = compare(runs=1, days=3, population=8, daily=2, alternative=policy)
    assert result["scenarios"]["alternative"][0]["policy"]["due_weight"] == 6
    assert result["summary"]["alternative"]["qualifying_rate"]["sd"] is None


def test_comparison_cli(tmp_path, capsys):
    path = tmp_path / "absent.db"
    main(["--db", str(path), "simulate", "--runs", "2", "--days", "2",
          "--population", "5", "--daily", "2", "--alternative-due-weight", "6"])
    result = json.loads(capsys.readouterr().out)
    assert result["runs"] == 2
    assert "alternative" in result["scenarios"]
    assert not path.exists()


def test_invalid_runs():
    with pytest.raises(ValueError):
        compare(runs=0)
