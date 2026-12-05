"""Scripted five-question walkthrough using an expendable database."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from .database import connect
from .synthetic import seed
from .engine import select_questions
from .session import create_session, next_question, submit, question_feedback, mastery_report
from .retention_selection import focused_ids
from .retention_policy import RetentionPolicy
from .mastery import Policy


def demonstrate(stream, *, interactive=False, read=input):
    with TemporaryDirectory(prefix="ham-lme-demo-") as directory:
        path = Path(directory)/"demo.db"
        seed(path)
        questions = select_questions(path,5,("T",),synthetic=True,
            include=tuple(f"SYN-T-{i:02}" for i in range(1,6)),
            shuffle_questions=False,shuffle_answers=False)
        sid = create_session(path,questions,adaptive=True,
            mastery_policy=Policy((1,2,4,8),2),shuffle_answers=False)
        print("Test Foundry | Five-question demonstration (fictional data)",file=stream)
        print("First answer deliberately incorrect; subsequent answers correct.",file=stream)
        for n in range(100):
            current = next_question(path,sid)
            if current is None:
                break
            position,q = current
            correct = next(i for i,c in enumerate(q.choices) if c[0]==q.correct_choice)
            letter = "ABCD"[(correct+1)%4 if n==0 else correct]
            submit(path,sid,position,letter+"C",1.0)
            feedback = question_feedback(path,sid,position,answered=True)
            interval = feedback["interval"]
            print(f"{n+1:2}. {q.official_id} {'miss' if n==0 else 'correct'}: "
                  f"{feedback['status']} {feedback['level']}/{feedback['levels']}"
                  + (f"; next after {interval} intervening" if interval is not None else ""),file=stream)
        else:
            raise ValueError("Demonstration exceeded presentation limit")
        report = mastery_report(path,sid)
        print("Outcome:",report["outcome"],file=stream)
        now = datetime.now(timezone.utc)
        policy = RetentionPolicy()
        ids = [q.id for q in questions]
        with closing(connect(path)) as db:
            for days in (0,1,2,7,30):
                due = focused_ids(db,ids,now+timedelta(days=days),policy,due=True)
                print(f"Simulated +{days:2} days: {len(due)}/5 due for review",file=stream)
        if interactive:
            retention_walkthrough(path, questions, now, stream, read)
        return report["outcome"]


def retention_walkthrough(path, questions, now, stream, read):
    """Advance virtual time and conduct adaptive retention reviews."""
    from math import isfinite
    from .retention import history
    from .retention_state import reconstruct
    policy = RetentionPolicy()
    ids = [q.id for q in questions]
    elapsed = 0.0
    while True:
        with closing(connect(path)) as db:
            due = focused_ids(db, ids, now, policy, due=True)
            weak = focused_ids(db, ids, now, policy, weak=True)
            print(f"Virtual day {elapsed:g}: {len(due)}/5 due", file=stream)
            print(f"Weak questions: {len(weak)}/5", file=stream)
            for q in questions:
                state = reconstruct(history(db,q.id),policy)
                if state is not None:
                    print(f"  {q.official_id}: interval {state.interval_days:g} days; "
                          f"retention {policy.retention(state.interval_days,state.elapsed(now)):.1%}",
                          file=stream)
        try:
            command = read("Advance days, R=review due/weak, Q=quit: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return
        if command == "q":
            return
        if command == "r":
            if not due and not weak:
                print("No questions due.",file=stream)
                continue
            selected = [q for q in questions if q.id in due or q.id in weak]
            sid = create_session(path,selected,adaptive=True,
                mastery_policy=Policy((1,2,4,8),2),wider=questions,shuffle_answers=False)
            while (current := next_question(path,sid)) is not None:
                position,q = current
                print(q.wording,file=stream)
                for letter,choice in zip("ABCD",q.choices):
                    print(f"{letter}. {choice[1]}",file=stream)
                try:
                    answer = read("Answer A-D (or Q to quit): ").strip().upper()
                except (EOFError, KeyboardInterrupt):
                    return
                if answer == "Q":
                    return
                if len(answer) != 1 or answer not in "ABCD":
                    print("Enter A, B, C or D.",file=stream)
                    continue
                result = submit(path,sid,position,answer+"C",0,timing_quality="unknown")
                # Only this private, expendable database receives virtual timestamps.
                with closing(connect(path)) as db, db:
                    db.execute("UPDATE attempt SET answered_at=? WHERE session_id=? AND position=?",
                               (now.isoformat(),sid,position))
                feedback = question_feedback(path,sid,position,answered=True)
                print(("Correct" if result.correct else "Incorrect") +
                      f": {feedback['status']} {feedback['level']}/{feedback['levels']}",file=stream)
                if feedback["interval"] is not None:
                    print(f"Next after {feedback['interval']} intervening",file=stream)
            print("Review outcome:",mastery_report(path,sid)["outcome"],file=stream)
            continue
        try:
            days = float(command)
            if not isfinite(days) or not 0 < days <= 36500:
                raise ValueError
            future = now + timedelta(days=days)
        except (ValueError,OverflowError):
            print("Enter positive days (up to 36500), R or Q.",file=stream)
            continue
        now = future
        elapsed += days
