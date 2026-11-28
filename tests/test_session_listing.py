from ham_lme.engine import select_questions
from ham_lme.session import create_session, list_sessions, next_question, submit
from ham_lme.cli import main


def test_list_sessions(sample_db, capsys):
    questions = select_questions(sample_db, 1, "TGE", synthetic=True, seed=42,
                                 as_of="2026-11-27")
    first = create_session(sample_db, questions, adaptive=True)
    pos, q = next_question(sample_db, first)
    answer = next(d for d, c in zip("ABCD", q.choices) if c[0] == q.correct_choice)
    submit(sample_db, first, pos, answer + "C", 1)
    second = create_session(sample_db, questions)
    rows = list_sessions(sample_db)
    assert [r["id"] for r in rows] == [second, first]
    assert rows[0]["completed"] is None
    assert rows[0]["mastered"] is None
    assert rows[1]["completed"] is not None
    assert rows[1]["population"] == rows[1]["answered"] == rows[1]["mastered"] == 1
    main(["--db", str(sample_db), "sessions"])
    output = capsys.readouterr().out
    assert "Unfinished" in output and "Completed" in output
    assert list_sessions(sample_db) == rows
