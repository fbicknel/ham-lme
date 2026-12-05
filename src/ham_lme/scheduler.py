"""Adaptive scheduling within a fixed candidate population."""
import json
import random
from dataclasses import asdict
from .mastery import Status
from .mastery_store import current_state
from .difficulty import summarize
from .retention import history


def filler_weight(evidence):
    """Bounded historical difficulty bonus; never exclude a mastered candidate."""
    return 1.0 + summarize(evidence)["difficulty"]


def choose_filler(db, sid, candidates, rng=random):
    if not candidates:
        return None
    weights = [filler_weight([e for e in history(db, row['question_id'])
                              if e.session_id != sid]) for row in candidates]
    return rng.choices(candidates, weights=weights, k=1)[0]


def configure(db, sid, initial, wider, shuffle_answers):
    db.execute("INSERT INTO adaptive_exam(session_id,shuffle_answers,outcome) VALUES (?,?,NULL)", (sid, int(shuffle_answers)))
    seen = set()
    for is_initial, questions in ((1, initial), (0, wider)):
        for q in questions:
            if q.id in seen:
                if is_initial:
                    raise ValueError("Initial population must be distinct")
                continue
            seen.add(q.id)
            db.execute("INSERT INTO adaptive_candidate VALUES (?,?,?,?,?,?)",
                       (sid, q.id, len(seen), is_initial, json.dumps(asdict(q)), current_state(db, sid, q.id).status.value))


def schedule(db, sid):
    """Append exactly one eligible presentation, or record termination."""
    config = db.execute("SELECT * FROM adaptive_exam WHERE session_id=?", (sid,)).fetchone()
    if config is None:
        return False
    rows = db.execute("SELECT * FROM adaptive_candidate WHERE session_id=? ORDER BY ordinal", (sid,)).fetchall()
    presented = [r[0] for r in db.execute(
        "SELECT question_id FROM exam_question WHERE session_id=? ORDER BY position", (sid,))]
    position = len(presented) + 1
    seen = set(presented)
    states = {r["question_id"]: current_state(db, sid, r["question_id"]) for r in rows}
    active = [r for r in rows if (r["initial"] or r["question_id"] in seen)]
    pending = [r for r in active if states[r["question_id"]].status == Status.REINFORCING]
    unseen = [r for r in active if r["initial"] and r["question_id"] not in seen]
    due = [r for r in pending if r["question_id"] in seen and (states[r["question_id"]].due is None or
           states[r["question_id"]].due <= position)]
    if due:
        chosen = min(due, key=lambda r: (states[r["question_id"]].due or 0, r["ordinal"]))
    elif unseen:
        chosen = min(unseen, key=lambda r: r["ordinal"])
    elif pending:
        filler = [r for r in rows if states[r["question_id"]].status == Status.MASTERED]
        local = [r for r in filler if r["initial"]]
        filler = local or filler
        alternatives = [r for r in filler if not presented or r["question_id"] != presented[-1]]
        chosen = choose_filler(db, sid, alternatives or filler)
    else:
        chosen = None
    if chosen is None:
        outcome = ("spacing_blocked" if pending else "cycle_exhausted" if any(
            states[r["question_id"]].status == Status.DEFERRED for r in active) else "mastered")
        db.execute("UPDATE adaptive_exam SET outcome=? WHERE session_id=?", (outcome, sid))
        return False
    snapshot = json.loads(chosen["snapshot"])
    safe = db.execute("SELECT shuffle_safe FROM question WHERE id=?", (chosen["question_id"],)).fetchone()[0]
    snapshot["choices"].sort(key=lambda c: c[0])
    if safe and config["shuffle_answers"]:
        random.shuffle(snapshot["choices"])
    db.execute("INSERT INTO exam_question VALUES (?,?,?,?)",
               (sid, position-1, chosen["question_id"], json.dumps(snapshot)))
    return True
