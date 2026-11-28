"""Transactional mastery storage; callers own the transaction."""
import json
from .mastery import Policy, State, Status, transition, new_exam


def configure(db, sid, policy):
    db.execute("INSERT INTO mastery_policy VALUES (?,?,?)",
               (sid, json.dumps(policy.backoff), policy.max_cycles))


def session_policy(db, sid):
    row = db.execute("SELECT * FROM mastery_policy WHERE session_id=?", (sid,)).fetchone()
    return Policy(tuple(json.loads(row["backoff"])), row["max_cycles"]) if row else None


def current_state(db, sid, qid):
    row = db.execute("""SELECT e.* FROM mastery_event e JOIN exam_question q
        ON q.session_id=e.session_id AND q.position=e.position
        WHERE e.session_id=? AND q.question_id=? ORDER BY e.position DESC LIMIT 1""",
        (sid, qid)).fetchone()
    if row:
        return State(Status(row["status"]), row["level"], row["failed_cycles"], row["due"])
    row = db.execute("SELECT * FROM question_mastery WHERE question_id=?", (qid,)).fetchone()
    return new_exam(State(Status(row["status"]), row["level"])) if row else State()


def rebuild(db, qid):
    """Reconstruct projection from surviving evidence in insertion order.

    Conventional attempts never establish reinforcement progression.
    Adaptive events record the outcome actually earned in that session.
    """
    state = State()
    rows = db.execute("""SELECT a.correct,a.confidence,e.status,e.level
        FROM attempt a JOIN exam_question q
        ON q.session_id=a.session_id AND q.position=a.position
        LEFT JOIN mastery_event e ON e.session_id=a.session_id AND e.position=a.position
        WHERE q.question_id=? ORDER BY a.rowid""", (qid,))
    for row in rows:
        if row["status"] is not None:
            state = State(Status(row["status"]), row["level"])
        elif not row["correct"] or row["confidence"] not in ("C","R"):
            state = State(Status.REINFORCING)
        elif state.status == Status.UNSEEN:
            state = State(Status.MASTERED, 4)
    db.execute("DELETE FROM question_mastery WHERE question_id=?", (qid,))
    if state.status != Status.UNSEEN:
        status = "mastered" if state.status == Status.MASTERED else "reinforcing"
        db.execute("INSERT INTO question_mastery VALUES (?,?,?)",
                   (qid, status, state.level))


def record(db, sid, position, qid, result, policy, prior):
    if policy is not None:
        state = transition(prior, result.correct, result.confidence, position + 1, policy)
        db.execute("INSERT INTO mastery_event VALUES (?,?,?,?,?,?)",
                   (sid, position, state.status.value, state.level, state.failed_cycles, state.due))
    rebuild(db, qid)
