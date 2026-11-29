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
    assert load_config(path) == Config(75, Policy((2, 4), None))

@pytest.mark.parametrize("value", ["-1", "101", "true", "2.5", "'30'"])
def test_invalid_percent(tmp_path, value):
    path = tmp_path / "config.yaml"
    path.write_text("mastery:\n  outstanding_percent: " + value)
    with pytest.raises(ValueError, match="outstanding_percent"):
        load_config(path)

def test_outstanding_selection(sample_db):
    kwargs = dict(synthetic=True, as_of="2026-11-27", seed=42)
    questions = select_questions(sample_db, 3, "TGE", **kwargs)
    sid = create_session(sample_db, questions)
    q = questions[0]
    wrong = next(d for d,c in zip("ABCD", q.choices) if c[0] != q.correct_choice)
    submit(sample_db, sid, 0, wrong + "C", 1)
    selected = select_questions(sample_db, 1, "TGE", outstanding_percent=100, **kwargs)
    assert selected[0].id == q.id
    selected = select_questions(sample_db, 3, "TGE", outstanding_percent=100, **kwargs)
    assert len({q.id for q in selected}) == 3
