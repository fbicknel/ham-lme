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


def test_retention_report(sample_db):
    from datetime import datetime, timezone
    from contextlib import closing
    from ham_lme.database import connect
    from ham_lme.analytics import retention_report
    from ham_lme.retention_policy import RetentionPolicy
    from ham_lme.session import next_question
    questions = select_questions(sample_db, 1, "T", synthetic=True, seed=42)
    sid = create_session(sample_db, questions, adaptive=True)
    pos, q = next_question(sample_db, sid)
    answer = next(d for d, c in zip("ABCD", q.choices) if c[0] == q.correct_choice)
    submit(sample_db, sid, pos, answer + "C", 5)
    with closing(connect(sample_db)) as db, db:
        db.execute("UPDATE attempt SET answered_at='2026-01-01 00:00:00'")
    before = sample_db.read_bytes()
    report = retention_report(sample_db, datetime(2026, 1, 5, tzinfo=timezone.utc), RetentionPolicy())
    assert report["due"] == report["scheduled"] == 1
    assert report["overdue_mean"] == report["overdue_p95"] == 2
    row = report["questions"][0]
    assert row["elapsed_ratio"] == 2
    assert row["attempts"] == row["qualifying"] == row["correct"] == 1
    assert row["median_seconds"] == 5
    assert sample_db.read_bytes() == before


def test_empty_retention_report(sample_db):
    from datetime import datetime, timezone
    from ham_lme.analytics import retention_report
    from ham_lme.retention_policy import RetentionPolicy
    report = retention_report(sample_db, datetime.now(timezone.utc), RetentionPolicy())
    assert report["questions"] == []
    assert report["due"] == 0
    assert report["overdue_p95"] is None
