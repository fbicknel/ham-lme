"""Transactional mastery storage; callers own the transaction."""
import json
from .mastery import Policy, State, Status, transition, new_exam, qualifies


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
    state = new_exam(State(Status(row["status"]), row["level"])) if row else State()
    policy = session_policy(db, sid)
    if policy and state.status == Status.REINFORCING and state.level >= len(policy.backoff):
        state = State(Status.REINFORCING)
    return state


def mixer_transition(prior, correct, confidence, position, policy):
    """Record supplemental evidence without consuming a target cycle budget."""
    if not qualifies(correct, confidence):
        return transition(State(), correct, confidence, position, policy)
    if prior.status == Status.DEFERRED or (prior.due is not None and position < prior.due):
        return prior
    return transition(prior, correct, confidence, position, policy)


def rebuild(db, qid, *, reconcile=False):
    """Reconstruct projection from surviving evidence in insertion order.

    Conventional attempts never establish reinforcement progression.
    Adaptive events record the outcome actually earned in that session.
    """
    state = State()
    rows = db.execute("""SELECT a.session_id,a.position,a.correct,CASE WHEN EXISTS (SELECT 1 FROM instructional_access i
        WHERE i.session_id=a.session_id AND i.position=a.position AND i.phase='before')
        THEN 'G' ELSE a.confidence END AS confidence,e.status,e.level,e.failed_cycles,e.due,
        m.position AS mixer_position
        FROM attempt a JOIN exam_question q
        ON q.session_id=a.session_id AND q.position=a.position
        LEFT JOIN mastery_event e ON e.session_id=a.session_id AND e.position=a.position
        LEFT JOIN adaptive_mixer m ON m.session_id=a.session_id AND m.position=a.position
        WHERE q.question_id=? ORDER BY a.rowid""", (qid,))
    sessions = {}
    for row in rows:
        if row["confidence"] is None:
            # Practice correctness is not confidence-qualified Learning evidence.
            if not row["correct"]:
                state = State(Status.REINFORCING)
                sessions.clear()
            continue
        if reconcile and row["status"] is not None:
            sid = row["session_id"]
            policy = session_policy(db, sid)
            prior = sessions.get(sid, new_exam(state))
            if prior.status == Status.REINFORCING and prior.level >= len(policy.backoff):
                prior = State(Status.REINFORCING)
            position = row["position"] + 1
            # Retained answers remain evidence, but cannot earn credit for
            # reinforcement that would have been ineligible after deletion.
            if row["mixer_position"] is not None:
                earned = mixer_transition(prior, bool(row["correct"]), row["confidence"], position, policy)
            elif prior.status == Status.DEFERRED or (prior.due is not None and position < prior.due):
                if not row["correct"] or row["confidence"] not in ("C","R"):
                    prior = State(Status.REINFORCING, 0, prior.failed_cycles)
                earned = prior
            else:
                earned = transition(prior, bool(row["correct"]), row["confidence"], position, policy)
            sessions[sid] = earned
            state = earned
            db.execute("UPDATE mastery_event SET status=?,level=?,failed_cycles=?,due=?,prior_status=?,prior_level=? WHERE session_id=? AND position=?",
                       (earned.status.value, earned.level, earned.failed_cycles, earned.due, prior.status.value, prior.level, sid, row["position"]))
        elif row["status"] is not None:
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
        assisted = db.execute("""SELECT 1 FROM instructional_access
            WHERE session_id=? AND position=? AND phase='before'""", (sid,position)).fetchone()
        mixer = db.execute("SELECT 1 FROM adaptive_mixer WHERE session_id=? AND position=?",
                           (sid, position)).fetchone()
        apply = mixer_transition if mixer else transition
        state = apply(prior, result.correct, "G" if assisted else result.confidence, position + 1, policy)
        db.execute("INSERT INTO mastery_event (session_id,position,status,level,failed_cycles,due,prior_status,prior_level) VALUES (?,?,?,?,?,?,?,?)",
                   (sid, position, state.status.value, state.level, state.failed_cycles, state.due, prior.status.value, prior.level))
    rebuild(db, qid)
