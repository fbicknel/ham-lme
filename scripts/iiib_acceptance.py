"""Launch the checkout with temporary Phase IIIb manual acceptance data."""
from contextlib import chdir, closing
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory


def prepare():
    from ham_lme import database, practice_definition, practice_profile, session, synthetic
    from ham_lme.engine import select_questions
    from ham_lme.paths import database_path

    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    synthetic.seed(path)
    # The synthetic pool references a figure without providing a desktop asset.
    with closing(database.connect(path)) as db, db:
        db.execute("UPDATE question SET withdrawn=1 WHERE figure IS NOT NULL")
    questions = select_questions(path, 5, "T", synthetic=True, seed=13,
                                 as_of="2026-12-10", shuffle_answers=False,
                                 shuffle_questions=False)
    sid = session.create_session(path, questions, name="Learning check")
    # Leave the final question for the owner. Ensure there is a missed answer.
    for i in range(4):
        pos, question = session.next_question(path, sid)
        letter = next(k for k, choice in zip("ABCD", question.choices)
                      if (choice[0] == question.correct_choice) == (i != 0))
        session.submit(path, sid, pos, letter + "C", 1.5)
    source, = practice_profile.available(path, "amateur-radio", "T", synthetic=True)
    practice_definition.create_definition(
        path, "amateur-radio", ("T",), "Practice check", synthetic=True,
        source_quotas=((source["source_id"], 3),), profile_reference="IIIb synthetic check")
    return path


def main():
    if len(sys.argv) != 1:
        raise SystemExit("Run without arguments in the project virtual environment")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    with TemporaryDirectory(prefix="ham-lme-iiib-") as directory, chdir(directory):
        root = Path.cwd()
        for key in ("DATA", "CONFIG", "CACHE", "STATE"):
            os.environ[f"XDG_{key}_HOME"] = str(root / key.lower())
        from ham_lme import cli
        path = prepare()
        print("Disposable acceptance database:", path, flush=True)
        while True:
            cli.main(["--db", str(path), "menu"])
            try:
                again = input("Reopen the same test menu? [y/N] (No removes test data) ")
            except EOFError:
                return
            if again.strip().lower() not in ("y", "yes"):
                return


if __name__ == "__main__":
    main()
