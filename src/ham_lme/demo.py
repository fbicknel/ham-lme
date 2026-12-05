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


def demonstrate(stream):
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
        return report["outcome"]
