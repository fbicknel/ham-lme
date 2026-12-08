from pathlib import Path
import pytest
from ham_lme.config import Config, load_config
from ham_lme.engine import select_questions
from ham_lme.session import create_session, submit
from ham_lme.mastery import Policy

def test_config_defaults(tmp_path):
    assert load_config(tmp_path / "missing.yaml") == Config()
    example = Path(__file__).resolve().parents[1] / "config.example.yaml"
    assert load_config(example) == Config()

def test_config_override(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("mastery:\n  outstanding_percent: 75\n  max_cycles: null\n  backoff: [2, 4]\n")
    with pytest.warns(FutureWarning, match='deprecated'):
        assert load_config(path) == Config(Policy((2, 4), None))

@pytest.mark.parametrize("value", ["-1", "101", "true", "2.5", "'30'"])
def test_invalid_percent(tmp_path, value):
    path = tmp_path / "config.yaml"
    path.write_text("mastery:\n  outstanding_percent: " + value)
    with pytest.warns(FutureWarning, match="outstanding_percent"):
        assert load_config(path) == Config()

def test_required_order_preserved(sample_db):
    kwargs = dict(synthetic=True, as_of="2026-11-27", seed=42)
    questions = select_questions(sample_db, 3, "TGE", **kwargs)
    ids = tuple(q.official_id for q in reversed(questions))
    selected = select_questions(sample_db, 3, "TGE", include=ids, **kwargs)
    assert tuple(q.official_id for q in selected) == ids


@pytest.mark.parametrize("value,expected", [("true", True), ("false", False)])
def test_active_mastery_config(tmp_path, value, expected):
    path = tmp_path / "config.yaml"
    path.write_text("show_active_mastery: " + value)
    assert load_config(path).show_active_mastery is expected


@pytest.mark.parametrize("value", ["null", "1", "'true'", "[]"])
def test_active_mastery_config_invalid(tmp_path, value):
    path = tmp_path / "config.yaml"
    path.write_text("show_active_mastery: " + value)
    with pytest.raises(ValueError, match="show_active_mastery"):
        load_config(path)
