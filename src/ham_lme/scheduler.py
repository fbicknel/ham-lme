"""Adaptive scheduling within a fixed candidate population."""
from collections import Counter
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


def configure(db, sid, initial, wider, shuffle_answers, *, focused=False):
    db.execute("INSERT INTO adaptive_exam(session_id,shuffle_answers,outcome,focused) VALUES (?,?,NULL,?)", (sid, int(shuffle_answers), int(focused)))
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


def obligations(db, sid, rows, focused, presented):
    """Return current session targets, independently of repertoire mastery.

    For focused sessions a mixer becomes a target only on explicit promotion.
    A satisfied target reused as a mixer can likewise be deferred.
    """
    if not focused:
        return [r for r in rows if r["initial"] or r["question_id"] in presented]
    latest = {}
    promoted = set()
    for event in db.execute("""SELECT q.question_id, m.position AS mixer_position, m.decision
        FROM exam_question q LEFT JOIN adaptive_mixer m
        ON m.session_id=q.session_id AND m.position=q.position
        WHERE q.session_id=? ORDER BY q.position""", (sid,)):
        qid = event["question_id"]
        latest[qid] = (event["mixer_position"], event["decision"])
        if event["decision"] == "reinforce":
            promoted.add(qid)
    return [r for r in rows if (r["initial"] or r["question_id"] in promoted)
            and (latest.get(r["question_id"], (None, None))[0] is None
                 or latest[r["question_id"]][1] == "reinforce")]


def _recommended(db, sid, settings, states, presented, rows, pending):
    from datetime import datetime, timezone
    from .recommended import Coverage, next_recommended
    from .retention_selection import due_reviews, RetentionPolicy

    # The first retained attempt identifies a lifetime introduction. Rebuild
    # from committed answers so resume and rollback need no second counter.
    first = db.execute("""
        SELECT q.question_id, a.session_id, a.position
        FROM attempt a JOIN exam_question q USING(session_id, position)
        WHERE a.rowid IN (
            SELECT min(t.rowid) FROM attempt t JOIN exam_question e USING(session_id, position)
            GROUP BY e.question_id
        )""")
    known = set()
    last_new = 0
    for qid, session, pos in first:
        known.add(qid)
        if session == sid:
            last_new = max(last_new, pos + 1)
    coverage = Coverage(settings["recommended_interval"], len(presented), last_new)
    seen = set(presented)
    by_id = {r["question_id"]: r for r in rows}
    unused = [i for i in by_id if i not in seen]

    def reviews():
        mastered = (i for i in unused if states[i].status == Status.MASTERED)
        deadlines = due_reviews(db, mastered, datetime.now(timezone.utc),
                                RetentionPolicy(**settings["recommended_retention"]))
        yield from sorted(deadlines, key=deadlines.get)

    chosen = next_recommended(coverage, states,
        unseen=(i for i in unused if i not in known), reviews=reviews())
    if chosen is not None:
        return by_id[chosen]
    # Conventional or Practice evidence can exist without a mastery record.
    for i in unused:
        if states[i].status == Status.UNSEEN:
            return by_id[i]
    candidates = [by_id[i] for i in unused if states[i].status == Status.MASTERED]
    if not candidates and pending:
        mastered = [i for i in by_id if states[i].status == Status.MASTERED]
        candidates = [by_id[i] for i in mastered if i != presented[-1]] or [by_id[i] for i in mastered]
    return choose_filler(db, sid, candidates)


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
    active = obligations(db, sid, rows, config["focused"], seen)
    pending = [r for r in active if states[r["question_id"]].status == Status.REINFORCING]
    unseen = [r for r in active if r["initial"] and r["question_id"] not in seen]
    due = [r for r in pending if r["question_id"] in seen and (states[r["question_id"]].due is None or
           states[r["question_id"]].due <= position)]
    mixer = False
    raw = db.execute("SELECT selection_telemetry FROM exam_session WHERE id=?", (sid,)).fetchone()[0]
    settings = json.loads(raw) if raw else {}
    if isinstance(settings, dict) and "recommended_interval" in settings:
        chosen = _recommended(db, sid, settings, states, presented, rows, pending)
    elif due:
        chosen = min(due, key=lambda r: (states[r["question_id"]].due or 0, r["ordinal"]))
    elif unseen:
        chosen = min(unseen, key=lambda r: r["ordinal"])
    elif pending and config["focused"]:
        # Replenish prospectively from the frozen repertoire. Never borrow a
        # target before its due position or repeat a mixer while fresh ones exist.
        blocked = {r["question_id"] for r in active
                   if states[r["question_id"]].status != Status.MASTERED}
        eligible = [r for r in rows if r["question_id"] not in blocked]
        fresh = [r for r in eligible if r["question_id"] not in seen]
        if fresh:
            chosen = choose_filler(db, sid, fresh)
        else:
            alternatives = [r for r in eligible if r["question_id"] != presented[-1]]
            available = alternatives or eligible
            counts = Counter(presented)
            least = min((counts[r["question_id"]] for r in available), default=0)
            chosen = choose_filler(db, sid, [r for r in available
                                             if counts[r["question_id"]] == least])
        mixer = chosen is not None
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
    if "key" in snapshot:
        # Typed candidate order and shuffle permission are frozen at creation.
        safe = snapshot["shuffle_safe"]
    else:
        safe = db.execute("SELECT shuffle_safe FROM question WHERE id=?", (chosen["question_id"],)).fetchone()[0]
        snapshot["choices"].sort(key=lambda c: c[0])
    if safe and config["shuffle_answers"]:
        random.shuffle(snapshot["choices"])
    db.execute("INSERT INTO exam_question VALUES (?,?,?,?)",
               (sid, position-1, chosen["question_id"], json.dumps(snapshot)))
    if mixer:
        db.execute("INSERT INTO adaptive_mixer(session_id,position) VALUES (?,?)",
                   (sid, position-1))
    return True
