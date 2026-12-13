"""Cross-version smoke test, run only by the isolated wheel upgrade job."""
from contextlib import closing
from importlib.metadata import version
from pathlib import Path
import sys

from ham_lme import database, session, synthetic
from ham_lme.engine import select_questions


def answer(path, sid):
    position, question = session.next_question(path, sid)
    letter = next(label for label, choice in zip("ABCD", question.choices)
                  if choice[0] == question.correct_choice)
    session.submit(path, sid, position, letter + "C", 1.5)


def populate(path):
    assert version("ham-lme") == "1.4.2"
    assert len(database.MIGRATIONS) == 21
    assert not path.exists()
    synthetic.seed(path)
    questions = select_questions(path, 5, "T", synthetic=True, seed=81,
                                 as_of="2026-12-10")
    done = session.create_session(path, questions[:1], name="Finished")
    answer(path, done)
    assert session.session_status(path, done)["completed"]
    active = session.create_session(path, questions[1:], adaptive=True,
                                    shuffle_answers=False, name="Unfinished")
    answer(path, active)
    assert session.next_question(path, active) is not None


def inspect(path, schema):
    with closing(database.connect(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        return [
            [tuple(row) for row in db.execute(query)]
            for query in (
                "SELECT id,name,completed_at FROM exam_session ORDER BY id",
                "SELECT * FROM exam_question ORDER BY session_id,position",
                "SELECT rowid,* FROM attempt ORDER BY rowid",
                "SELECT * FROM mastery_event ORDER BY rowid",
            )
        ]


def verify(path):
    from ham_lme import examination_results
    backup, = path.parent.glob(path.name + ".schema-21-*.bak")
    old = inspect(backup, 21)
    assert inspect(path, len(database.MIGRATIONS)) == old
    (done, label, completed), (active, other, unfinished) = old[0]
    assert (label, other) == ("Finished", "Unfinished")
    assert completed and unfinished is None
    assert len(old[2]) == 2 and old[3]
    report = examination_results.read(path, done)
    assert report.questions[0].outcome == "correct"
    assert report.presentations[0].confidence == "C"
    assert session.next_question(path, active) == session.next_question(backup, active)
    answer(path, active)
    assert session.session_status(path, active)["answered"] == 2
    assert inspect(backup, 21) == old
    print("Installed wheel upgrade passed from schema 21 to", len(database.MIGRATIONS))


if __name__ == "__main__":
    if not __debug__ or sys.prefix == sys.base_prefix:
        raise SystemExit("Use an isolated virtual environment with assertions enabled")
    assert Path(database.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
    {"populate": populate, "verify": verify}[sys.argv[1]](Path(sys.argv[2]))
