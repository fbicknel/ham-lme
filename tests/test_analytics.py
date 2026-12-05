from ham_lme.analytics import scheduling
from ham_lme.engine import select_questions
from ham_lme.session import create_session, submit
from ham_lme.cli import main


def test_scheduling_opportunities(sample_db):
    questions = select_questions(sample_db, 2, "T", synthetic=True, seed=42)
    sid = create_session(sample_db, questions)
    create_session(sample_db, list(questions))
    q = questions[0]
    answer = next(d for d, c in zip("ABCD", q.choices) if c[0] == q.correct_choice)
    submit(sample_db, sid, 0, answer + "C", 5)
    before = sample_db.read_bytes()
    report = scheduling(sample_db)
    assert report["sessions"] == 1
    assert report["unknown_sessions"] == 1
    rows = report["questions"]
    assert len(rows) == 10
    assert sum(r["eligible"] for r in rows) == 10
    assert sum(r["selected"] for r in rows) == 2
    assert sum(r["answered"] for r in rows) == 1
    assert sum(r["missed"] for r in rows) == 8
    assert sample_db.read_bytes() == before


def test_scheduling_cli_csv(sample_db, capsys):
    main(["--db", str(sample_db), "analyze", "scheduling", "--format", "csv"])
    assert capsys.readouterr().out.startswith("revision_id,official_id,")
