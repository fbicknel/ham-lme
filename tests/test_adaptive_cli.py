import pytest
from contextlib import closing
from ham_lme.cli import main
from ham_lme.database import connect
from ham_lme.plan import load_plan
from ham_lme import cli


def test_adaptive_cli(sample_db, monkeypatch):
    monkeypatch.setattr(cli, "run", lambda *args, **kwargs: None)
    main(["--db", str(sample_db), "exam", "--synthetic", "--questions", "2",
          "--max-mastery-cycles", "3"])
    with closing(connect(sample_db)) as db:
        assert db.execute("SELECT max_cycles FROM mastery_policy").fetchone()[0] == 3
        assert db.execute("SELECT count(*) FROM adaptive_candidate WHERE initial=1").fetchone()[0] == 2


def test_unlimited_cli(sample_db, monkeypatch):
    monkeypatch.setattr(cli, "run", lambda *args, **kwargs: None)
    main(["--db", str(sample_db), "exam", "--synthetic", "--questions", "2",
          "--until-mastered"])
    with closing(connect(sample_db)) as db:
        assert db.execute("SELECT max_cycles FROM mastery_policy").fetchone()[0] is None


def test_mastery_plan(tmp_path):
    path = tmp_path / "plan.yaml"
    path.write_text("version: 1\nexam: {questions: 2, classes: [T]}\nmastery: {backoff: [1, 3], max_cycles: 4}\n")
    policy = load_plan(path).mastery
    assert policy.backoff == (1,3)
    assert policy.max_cycles == 4


def test_invalid_mastery_plan(tmp_path):
    path = tmp_path / "plan.yaml"
    path.write_text("version: 1\nexam: {questions: 2, classes: [T]}\nmastery: {max_cycles: 0}\n")
    with pytest.raises(ValueError):
        load_plan(path)


@pytest.mark.parametrize("flag,expected", [
    ("--show-active-mastery", True), ("--no-show-active-mastery", False),
])
def test_active_mastery_cli_override(sample_db, monkeypatch, flag, expected):
    calls = []
    monkeypatch.setattr(cli, "run", lambda *a, **kw: calls.append(kw))
    main(["--db", str(sample_db), "exam", "--synthetic", "--questions", "2", flag])
    assert calls[0]["show_active_mastery"] is expected


def test_cli_resume_preserves_explicit_mastery_display(sample_db, monkeypatch):
    from ham_lme.engine import select_questions
    from ham_lme.session import create_session
    sid = create_session(sample_db, select_questions(sample_db, 2, "T", synthetic=True),
                         presentation_options={"show_active_mastery": False})
    calls = []
    monkeypatch.setattr(cli, "run", lambda *a, **kw: calls.append(kw))
    main(["--db", str(sample_db), "resume", str(sid)])
    assert calls[0]["show_active_mastery"] is False
