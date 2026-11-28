from ham_lme.engine import select_questions, evaluate
from ham_lme.tui import question_lines, evaluation_lines, wrap_lines, score_lines
from ham_lme.engine import statistics
from ham_lme.cli import main

def test_question_hides_identity(sample_db):
    q = select_questions(sample_db,1,"T",synthetic=True,seed=1)[0]
    lines = question_lines(q)
    assert q.official_id not in "\n".join(lines)
    assert all(any(line.startswith(c+". ") for line in lines) for c in "ABCD")

def test_evaluation(sample_db):
    q = select_questions(sample_db,1,"T",synthetic=True,seed=1)[0]
    a = evaluate(q,"AC")
    lines = evaluation_lines(a)
    assert q.official_id in lines[0]
    assert "Your answer: A (C)" in lines
    assert ("CORRECT" if a.correct else "INCORRECT") in lines

def test_wrapping():
    assert wrap_lines(["abcdef",""],3) == ["abc","def",""]

def test_score_lines():
    assert score_lines(statistics([]))[0] == "Overall: 0/0 correct; 0 qualifying correct"

def test_cli_seed(tmp_path):
    path = tmp_path/"demo.db"
    main(["--db",str(path),"seed-demo"])
    assert path.exists()


def test_hanging_indent():
    assert wrap_lines(["A. alpha beta gamma"],12) == ["A. alpha","   beta","   gamma"]

def test_paragraphs():
    assert wrap_lines(["one\n\ntwo"],12) == ["one","","two"]


def test_feedback_singular():
    from ham_lme.tui import feedback_lines
    info = dict(status="reinforcing", level=0, levels=4, prior=None,
                failed_cycles=0, max_cycles=2, interval=1, presentations=1, incorrect=1)
    lines = feedback_lines(info, answered=True)
    assert "1 intervening question (minimum)" in lines[1]
    assert "1 presentation |" in lines[2]


def test_old_schema_message(tmp_path, capsys):
    import pytest
    from ham_lme.database import connect, MIGRATIONS
    from contextlib import closing
    path = tmp_path / "old.db"
    with closing(connect(path)) as db:
        db.executescript(MIGRATIONS[0] + "PRAGMA user_version=1;")
    with pytest.raises(SystemExit):
        main(["--db",str(path),"resume"])
    assert "Database upgrade required" in capsys.readouterr().err
