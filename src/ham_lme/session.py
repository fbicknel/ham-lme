"""Persistent examination sessions with immutable question snapshots."""
from contextlib import closing
from datetime import datetime, timezone
from .retention_selection import due_reviews, focused_ids, NoEligibleQuestions, selection_weights, weighted_sample
from .retention_policy import RetentionPolicy
from dataclasses import asdict
import json
import math
import random
import unicodedata
from .database import connect
from .exam_category import is_practice, require_learning
from . import mastery_store, scheduler, session_scope
from .engine import Question, Attempt, evaluate, statistics
from .answer_formats import ChoiceKey, ChoiceResponse, SINGLE_CHOICE, evaluate_learning
from .question_presentation import SessionChoice, TypedAttempt

def _decode(snapshot):
    data = json.loads(snapshot)
    data["choices"] = tuple(tuple(c) for c in data["choices"])
    if "key" in data:
        key = data["key"]
        data["key"] = ChoiceKey(key["kind"], tuple(key["correct_ids"]))
        return SessionChoice(**data)
    return Question(**data)

def create_session(path, questions, *, mastery_policy=None, adaptive=False,
                   wider=(), shuffle_answers=True, name=None, presentation_options=None, focused=None):
    with closing(connect(path)) as db, db:
        return _create_session(db, questions, mastery_policy=mastery_policy, adaptive=adaptive,
                               wider=wider, shuffle_answers=shuffle_answers, name=name,
                               presentation_options=presentation_options, focused=focused)


def _create_session(db, questions, *, mastery_policy=None, adaptive=False,
                    wider=(), shuffle_answers=True, name=None, presentation_options=None, focused=None):
    telemetry = getattr(questions, 'telemetry', None)
    if focused is None:
        focused = bool(telemetry and any(telemetry.get(k) for k in ('weak', 'due', 'unseen')))
    questions = list(questions)
    if not questions:
        raise ValueError("An exam requires questions")
    label, key = _name(name)
    sid = db.execute("INSERT INTO exam_session(name,name_key,presentation_options) VALUES (?,?,?)",
                     (label,key,json.dumps(presentation_options) if presentation_options is not None else None)).lastrowid
    if telemetry is not None:
        db.execute("UPDATE exam_session SET selection_telemetry=? WHERE id=?",
                   (json.dumps(telemetry), sid))
    if mastery_policy is not None:
        mastery_store.configure(db, sid, mastery_policy)
    if adaptive:
        if mastery_policy is None:
            from .mastery import Policy
            mastery_store.configure(db, sid, Policy())
        scheduler.configure(db, sid, questions, wider, shuffle_answers, focused=focused)
        scheduler.schedule(db, sid)
        return sid
    db.executemany("INSERT INTO exam_question VALUES (?,?,?,?)",
        [(sid, i, q.id, json.dumps(asdict(q))) for i,q in enumerate(questions)])
    return sid

def retake_session(path, sid):
    """Create a fresh attempt from the original immutable population."""
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = _require(db, sid)
        adaptive = db.execute("SELECT * FROM adaptive_exam WHERE session_id=?", (sid,)).fetchone()
        options = json.loads(row["presentation_options"]) if row["presentation_options"] else None
        if adaptive:
            candidates = db.execute("SELECT * FROM adaptive_candidate WHERE session_id=? ORDER BY ordinal", (sid,)).fetchall()
            target = _create_session(db, [_decode(r["snapshot"]) for r in candidates if r["initial"]],
                adaptive=True, mastery_policy=mastery_store.session_policy(db, sid),
                wider=[_decode(r["snapshot"]) for r in candidates if not r["initial"]],
                shuffle_answers=bool(adaptive["shuffle_answers"]), presentation_options=options,
                focused=bool(adaptive["focused"]))
        else:
            questions = db.execute("SELECT snapshot FROM exam_question WHERE session_id=? ORDER BY position", (sid,)).fetchall()
            target = _create_session(db, [_decode(r["snapshot"]) for r in questions],
                                     presentation_options=options)
        session_scope._inherit(db, sid, target)
        return target


def presentation_options(path, sid):
    with closing(connect(path)) as db:
        raw = _require(db, sid)["presentation_options"]
        return json.loads(raw) if raw is not None else {"instant": True}


def _name(name):
    if name is None:
        return None, None
    label = name.strip()
    key = unicodedata.normalize("NFKC", label).casefold()
    if not label or key.isdecimal() or any(not c.isprintable() for c in label):
        raise ValueError("Session name must be nonempty, printable and not purely numeric")
    return label, key

def resolve_session(path, reference):
    with closing(connect(path)) as db:
        if isinstance(reference, int) or str(reference).strip().isdecimal():
            return _require(db, int(reference))["id"]
        _, key = _name(reference)
        row = db.execute("SELECT id FROM exam_session WHERE name_key=?", (key,)).fetchone()
        if row is None:
            raise ValueError("Unknown session")
        _require(db,row[0])
        return row[0]

def rename_session(path, sid, name):
    label, key = _name(name)
    with closing(connect(path)) as db, db:
        _require(db,sid)
        db.execute("UPDATE exam_session SET name=?,name_key=? WHERE id=?", (label,key,sid))

def archive_session(path, sid, archived=True):
    with closing(connect(path)) as db, db:
        _require(db,sid)
        db.execute("UPDATE exam_session SET archived_at=" +
                   ("CURRENT_TIMESTAMP" if archived else "NULL") + " WHERE id=?", (sid,))

def _require(db, sid):
    require_learning(db,sid)
    row = db.execute("SELECT * FROM exam_session WHERE id=?", (sid,)).fetchone()
    if row is None:
        raise ValueError("Unknown session")
    return row

def _next(db, sid):
    return db.execute("""
        SELECT q.* FROM exam_question q LEFT JOIN attempt a
        ON a.session_id=q.session_id AND a.position=q.position
        WHERE q.session_id=? AND a.position IS NULL ORDER BY q.position LIMIT 1
    """, (sid,)).fetchone()

def next_question(path, sid):
    with closing(connect(path)) as db:
        _require(db, sid)
        row = _next(db, sid)
        return (row["position"], _decode(row["snapshot"])) if row else None

def _pending_mixer(db, sid):
    row = db.execute("SELECT position FROM adaptive_mixer WHERE session_id=? AND decision='pending'",
                     (sid,)).fetchone()
    return row[0] if row else None


def pending_mixer(path, sid):
    """Position of an answered mixer awaiting a persistent learner decision."""
    with closing(connect(path)) as db:
        _require(db, sid)
        return _pending_mixer(db, sid)


def _advance(db, sid):
    if _pending_mixer(db, sid) is not None:
        return
    if _next(db, sid) is None and not scheduler.schedule(db, sid):
        db.execute("UPDATE exam_session SET completed_at=CURRENT_TIMESTAMP WHERE id=?", (sid,))
        report = _mastery_report(db, sid)
        if report is not None:
            db.execute("UPDATE adaptive_exam SET final_report=? WHERE session_id=?",
                       (json.dumps(report), sid))


def decide_mixer(path, sid, position, reinforce=False):
    """Commit the choice and next presentation in one transaction."""
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        _require(db, sid)
        if _pending_mixer(db, sid) != position or position is None:
            raise ValueError("No pending mixer decision at this position")
        db.execute("UPDATE adaptive_mixer SET decision=? WHERE session_id=? AND position=?",
                   ("reinforce" if reinforce else "defer", sid, position))
        _advance(db, sid)


def submit(path, sid, position, value, elapsed_seconds, *, timing_quality="measured"):
    """Legacy A-D plus CREG submission; never reinterpret typed responses."""
    def score(question):
        if isinstance(question, SessionChoice):
            raise ValueError("Typed question requires submit_choice with explicit positions and confidence")
        return evaluate(question,value)
    return _submit(path,sid,position,score,elapsed_seconds,timing_quality=timing_quality)


def submit_choice(path, sid, position, response, confidence, elapsed_seconds, *, timing_quality="measured"):
    """Submit explicit displayed positions and CREG for either choice representation."""
    def score(question):
        if isinstance(question, SessionChoice):
            result = question.evaluate_learning(response,confidence)
            return TypedAttempt(question,result.answer.displayed_positions,
                                result.answer.original_ids,result.confidence,result.correct)
        result = evaluate_learning(ChoiceKey(SINGLE_CHOICE,(question.correct_choice,)),
                                   tuple(c[0] for c in question.choices),response,confidence)
        return Attempt(question,"ABCD"[result.answer.displayed_positions[0]-1],
                       result.answer.original_ids[0],result.confidence,result.correct)
    return _submit(path,sid,position,score,elapsed_seconds,timing_quality=timing_quality)


def _submit(path, sid, position, score, elapsed_seconds, *, timing_quality):
    if timing_quality not in ("unknown", "measured", "interrupted"):
        raise ValueError("Invalid timing quality")
    if not math.isfinite(elapsed_seconds) or elapsed_seconds < 0:
        raise ValueError("Invalid elapsed time")
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        _require(db, sid)
        row = _next(db, sid)
        if row is None or row["position"] != position:
            raise ValueError("Question is not the next unanswered question")
        result = score(_decode(row["snapshot"]))
        # Reading an article during the presentation is not measured
        # independent response time, even if the caller did not mark a pause.
        assisted = db.execute("""SELECT 1 FROM instructional_access
            WHERE session_id=? AND position=? AND phase='before'""",
            (sid, position)).fetchone() is not None
        if assisted and timing_quality == "measured":
            timing_quality = "interrupted"
        policy = mastery_store.session_policy(db, sid)
        prior = mastery_store.current_state(db, sid, row["question_id"]) if policy else None
        typed = isinstance(result,TypedAttempt)
        db.execute("""INSERT INTO attempt
            (session_id,position,displayed_choice,original_choice,confidence,correct,elapsed_seconds,timing_quality)
            VALUES (?,?,?,?,?,?,?,?)""",
            (sid, position, None if typed else result.displayed_choice,
             None if typed else result.original_choice,
             result.confidence, int(result.correct), elapsed_seconds, timing_quality))
        if typed:
            db.execute("INSERT INTO typed_attempt VALUES (?,?,?,?)",
                       (sid,position,json.dumps(result.displayed_positions),json.dumps(result.original_ids)))
        mastery_store.record(db, sid, position, row['question_id'], result, policy, prior)
        if not result.correct:
            db.execute("UPDATE adaptive_mixer SET decision='pending' WHERE session_id=? AND position=?",
                       (sid, position))
        _advance(db, sid)
        return result

def _decode_attempt(db, row, sid):
    question = _decode(row["snapshot"])
    if isinstance(question,SessionChoice):
        answer = db.execute("SELECT displayed_positions,original_ids FROM typed_attempt WHERE session_id=? AND position=?",
                            (sid,row["position"])).fetchone()
        if answer is None or row["displayed_choice"] is not None or row["original_choice"] is not None:
            raise ValueError("Missing or inconsistent typed attempt")
        positions = tuple(json.loads(answer["displayed_positions"]))
        originals = tuple(json.loads(answer["original_ids"]))
        scored = question.evaluate_learning(ChoiceResponse(positions),row["confidence"])
        if (positions,originals,bool(row["correct"])) != (
                scored.answer.displayed_positions,scored.answer.original_ids,scored.correct):
            raise ValueError("Inconsistent typed attempt evidence")
        return TypedAttempt(question,positions,originals,row["confidence"],bool(row["correct"]))
    return Attempt(question,row["displayed_choice"],row["original_choice"],
                   row["confidence"],bool(row["correct"]))


def _load_attempts(db,sid):
    _require(db,sid)
    rows = db.execute("""SELECT a.*, q.snapshot FROM attempt a JOIN exam_question q
        ON q.session_id=a.session_id AND q.position=a.position
        WHERE a.session_id=? ORDER BY a.position""", (sid,)).fetchall()
    return [_decode_attempt(db,r,sid) for r in rows]


def load_attempts(path, sid):
    with closing(connect(path)) as db:
        db.execute("BEGIN")
        return _load_attempts(db,sid)


def session_statistics(path, sid):
    with closing(connect(path)) as db:
        db.execute("BEGIN")
        scope = session_scope._stored(db,sid)
        return statistics(_load_attempts(db,sid), memberships=scope["memberships"] if scope else None)


def session_status(path, sid):
    with closing(connect(path)) as db:
        row = _require(db, sid)
        total = db.execute("SELECT count(*) FROM exam_question WHERE session_id=?", (sid,)).fetchone()[0]
        answered = db.execute("SELECT count(*) FROM attempt WHERE session_id=?", (sid,)).fetchone()[0]
        return {"id": sid, "total": total, "answered": answered,
                "completed": row["completed_at"] is not None, "name": row["name"], "archived": row["archived_at"] is not None}


def latest_unfinished(path):
    with closing(connect(path)) as db:
        for row in db.execute("SELECT id FROM exam_session WHERE completed_at IS NULL AND archived_at IS NULL ORDER BY id DESC"):
            if not is_practice(db,row[0]):
                return row[0]
        raise ValueError("No unfinished examination")

def session_checkpoint(path, sid):
    """Capture the retained boundary, including the already scheduled question."""
    with closing(connect(path)) as db:
        row = _require(db, sid)
        answered = db.execute("SELECT count(*) FROM attempt WHERE session_id=?", (sid,)).fetchone()[0]
        total = db.execute("SELECT count(*) FROM exam_question WHERE session_id=?", (sid,)).fetchone()[0]
        adaptive = db.execute("SELECT outcome,final_report FROM adaptive_exam WHERE session_id=?", (sid,)).fetchone()
        return (answered, total, row["completed_at"], tuple(adaptive) if adaptive else None,
                _pending_mixer(db, sid))


def rollback_session(path, sid, checkpoint):
    """Undo only this sitting's committed answers and appended presentations."""
    answered, total, completed, adaptive, pending = checkpoint
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        _require(db, sid)
        ids = [r[0] for r in db.execute("""SELECT DISTINCT q.question_id FROM exam_question q
            JOIN attempt a ON a.session_id=q.session_id AND a.position=q.position
            WHERE q.session_id=? AND q.position>=?""", (sid, answered))]
        db.execute("UPDATE adaptive_mixer SET decision=NULL WHERE session_id=? AND position>=?",
                   (sid, answered))
        if pending is not None:
            db.execute("UPDATE adaptive_mixer SET decision='pending' WHERE session_id=? AND position=?",
                       (sid, pending))
        db.execute("DELETE FROM mastery_event WHERE session_id=? AND position>=?", (sid, answered))
        db.execute("DELETE FROM attempt WHERE session_id=? AND position>=?", (sid, answered))
        db.execute("DELETE FROM exam_question WHERE session_id=? AND position>=?", (sid, total))
        db.execute("UPDATE exam_session SET completed_at=? WHERE id=?", (completed, sid))
        if adaptive is not None:
            db.execute("UPDATE adaptive_exam SET outcome=?,final_report=? WHERE session_id=?", (*adaptive, sid))
        for qid in ids:
            mastery_store.rebuild(db, qid, reconcile=True)


def discard_session(path, sid):
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        _require(db, sid)
        ids = [r[0] for r in db.execute("SELECT DISTINCT question_id FROM exam_question WHERE session_id=?", (sid,))]
        for table in ("adaptive_candidate", "adaptive_exam", "mastery_event", "mastery_policy", "attempt", "exam_question"):
            db.execute(f"DELETE FROM {table} WHERE session_id=?", (sid,))
        db.execute("DELETE FROM exam_session WHERE id=?", (sid,))
        for qid in ids:
            mastery_store.rebuild(db, qid, reconcile=True)
        # A retained pending presentation may no longer be eligible after replay.
        from .mastery import Status
        for row in db.execute("""SELECT s.id FROM exam_session s JOIN adaptive_exam a
                ON a.session_id=s.id WHERE s.completed_at IS NULL""").fetchall():
            other = row["id"]
            pending = _next(db, other)
            if pending is None:
                continue
            if db.execute("SELECT 1 FROM adaptive_mixer WHERE session_id=? AND position=?",
                          (other, pending["position"])).fetchone():
                continue
            state = mastery_store.current_state(db, other, pending["question_id"])
            if state.status == Status.DEFERRED or (
                    state.due is not None and pending["position"] + 1 < state.due):
                db.execute("DELETE FROM exam_question WHERE session_id=? AND position=?",
                           (other, pending["position"]))
                if not scheduler.schedule(db, other):
                    db.execute("UPDATE exam_session SET completed_at=CURRENT_TIMESTAMP WHERE id=?", (other,))
                    report = _mastery_report(db, other)
                    db.execute("UPDATE adaptive_exam SET final_report=? WHERE session_id=?",
                               (json.dumps(report), other))


def mastery_report(path, sid):
    with closing(connect(path)) as db:
        return _mastery_report(db, sid)


def _mastery_report(db, sid):
    from .mastery import Status
    config = db.execute("SELECT outcome,final_report,focused FROM adaptive_exam WHERE session_id=?", (sid,)).fetchone()
    if config is None:
        return None
    if config["final_report"] is not None:
        return json.loads(config["final_report"])
    rows = db.execute("SELECT * FROM adaptive_candidate WHERE session_id=?", (sid,)).fetchall()
    presented = {r[0] for r in db.execute("SELECT question_id FROM exam_question WHERE session_id=?", (sid,))}
    initial = [r for r in rows if r["initial"]]
    external = [r for r in rows if not r["initial"] and r["question_id"] in presented]
    def state(r):
        return mastery_store.current_state(db, sid, r["question_id"]).status
    def counts(group):
        return {status.value: sum(state(r) == status for r in group) for status in Status}
    baseline_known = all(r["entry_status"] is not None for r in initial)
    answered = db.execute("SELECT count(*) FROM attempt WHERE session_id=?", (sid,)).fetchone()[0]
    qualifying = db.execute("SELECT count(*) FROM attempt a WHERE session_id=? AND correct=1 AND confidence IN ('C','R') AND NOT EXISTS (SELECT 1 FROM instructional_access i WHERE i.session_id=a.session_id AND i.position=a.position AND i.phase='before')", (sid,)).fetchone()[0]
    policy = mastery_store.session_policy(db, sid)
    scope = session_scope._stored(db, sid)
    classes = {c: {"population": 0, "mastered": 0}
               for c in (scope["qualifications"] if scope else "TGE")}
    membership = ({c:set(ids) for c,ids in scope["memberships"].items()}
                  if scope else None)
    for r in initial:
        codes = ([c for c,ids in membership.items() if r["question_id"] in ids]
                 if membership is not None else [_decode(r["snapshot"]).license_class])
        for code in codes:
            group = classes.setdefault(code, {"population": 0, "mastered": 0})
            group["population"] += 1
            group["mastered"] += int(state(r) == Status.MASTERED)
    # Lower bound: mandatory presentations and each independent spacing chain.
    # Chains may overlap; summing their spacing would overcount.
    seen = {r[0] for r in db.execute("""SELECT q.question_id FROM exam_question q
        JOIN attempt a ON a.session_id=q.session_id AND a.position=q.position
        WHERE q.session_id=?""", (sid,))}
    obligations = scheduler.obligations(db, sid, rows, config['focused'], presented)
    mandatory = longest = 0
    for r in obligations:
        st = mastery_store.current_state(db, sid, r["question_id"])
        if st.status == Status.DEFERRED:
            continue
        if st.status == Status.REINFORCING:
            count = len(policy.backoff) - st.level
            mandatory += count
            wait = max(0, (st.due or answered + 1) - answered - 1)
            longest = max(longest, wait + count + sum(policy.backoff[st.level+1:]))
        elif r["initial"] and r["question_id"] not in seen:
            mandatory += 1
    remaining = max(mandatory, longest)
    if config["outcome"]:
        remaining = 0
    outstanding = []
    for r in obligations:
        status = state(r)
        if status == Status.MASTERED:
            continue
        q = _decode(r["snapshot"])
        history = db.execute("""SELECT count(*), coalesce(sum(a.correct=0),0)
            FROM attempt a JOIN exam_question q
            ON q.session_id=a.session_id AND q.position=a.position
            WHERE a.session_id=? AND q.question_id=?""", (sid, r["question_id"])).fetchone()
        outstanding.append({"official_id": q.official_id, "wording": q.wording,
            "status": status.value, "external": not bool(r["initial"]),
            "presentations": history[0], "incorrect": history[1]})
    revocations = db.execute("""SELECT count(*) FROM mastery_event
        WHERE session_id=? AND prior_status='mastered' AND status!='mastered'""", (sid,)).fetchone()[0]
    retention_counts = {}
    if config["outcome"]:
        from .config import load_config
        at = datetime.now(timezone.utc)
        mastered_ids = [r["question_id"] for r in initial if state(r) == Status.MASTERED]
        due_count = len(due_reviews(db, mastered_ids, at, load_config().retention))
        retention_counts = {"mastered_due": due_count,
                            "mastered_not_due": len(mastered_ids) - due_count}
    return {**retention_counts, "outstanding": outstanding, "revocations": revocations,
            "classes": classes, "minimum_remaining": remaining,
            "population": len(initial), "presentations": answered,
            "qualifying": qualifying, "outcome": config["outcome"],
            "mastered_at_entry": sum(r["entry_status"] == "mastered" for r in initial) if baseline_known else None,
            "newly_mastered": sum(r["entry_status"] != "mastered" and state(r) == Status.MASTERED for r in initial) if baseline_known else None,
            "regressed": sum(r["entry_status"] == "mastered" and state(r) != Status.MASTERED for r in initial) if baseline_known else None,
            "external": {"population": len(external), **counts(external)},
            "policy": {"backoff": list(policy.backoff), "max_cycles": policy.max_cycles},
            **counts(initial)}


def _question_history(db, qid):
    row = db.execute("""SELECT count(*), coalesce(sum(a.correct=0),0)
        FROM attempt a JOIN exam_question q
        ON q.session_id=a.session_id AND q.position=a.position
        WHERE q.question_id=?""", (qid,)).fetchone()
    return {"presentations": row[0], "incorrect": row[1]}


def response_history(db, qid):
    rows = db.execute("""SELECT a.correct FROM attempt a JOIN exam_question q
        ON q.session_id=a.session_id AND q.position=a.position
        WHERE q.question_id=? ORDER BY a.rowid DESC LIMIT 20""", (qid,)).fetchall()
    return "".join("|" if r[0] else "." for r in reversed(rows))


def visual_question_history(path, qid):
    with closing(connect(path)) as db:
        return {**_question_history(db, qid), "symbols": response_history(db, qid)}


def retention_feedback(path, sid, position, policy):
    from .retention import history
    from .retention_state import reconstruct
    with closing(connect(path)) as db:
        row = db.execute("SELECT question_id FROM exam_question WHERE session_id=? AND position=?", (sid, position)).fetchone()
        if row is None:
            return None
        events = history(db, row[0])
        index = next((i for i, e in enumerate(events) if e.session_id == sid and e.position == position), None)
        if index is None:
            return None
        return reconstruct(events[:index], policy), reconstruct(events[:index+1], policy)


def question_history(path, qid):
    """Retained answered presentations for this exact question revision."""
    with closing(connect(path)) as db:
        return _question_history(db, qid)


def question_feedback(path, sid, position, *, answered=False):
    """Return per-presentation mastery and retained lifetime answer counts."""
    with closing(connect(path)) as db:
        policy = mastery_store.session_policy(db, sid)
        if policy is None:
            return None
        row = db.execute("SELECT question_id FROM exam_question WHERE session_id=? AND position=?",
                         (sid, position)).fetchone()
        if row is None:
            return None
        qid = row["question_id"]
        history = {**_question_history(db, qid), "symbols": response_history(db, qid)}
        prior = None
        if answered:
            event = db.execute("SELECT * FROM mastery_event WHERE session_id=? AND position=?",
                               (sid, position)).fetchone()
            if event is None:
                return None
            from .mastery import State, Status
            state = State(Status(event["status"]), event["level"], event["failed_cycles"], event["due"])
            if event["prior_status"] is not None:
                prior = (event["prior_status"], event["prior_level"])
        else:
            state = mastery_store.current_state(db, sid, qid)
        return {"status": state.status.value, "level": state.level,
                "levels": len(policy.backoff), "failed_cycles": state.failed_cycles,
                "max_cycles": policy.max_cycles, "prior": prior,
                "interval": state.due - position - 2 if answered and state.due is not None else None,
                **history}


def list_sessions(path, *, include_archived=False):
    """List retained sessions without changing their state."""
    with closing(connect(path)) as db:
        db.execute("BEGIN")
        result = []
        for row in db.execute("""SELECT id, created_at, completed_at, source_session_id, name, archived_at,
                datetime(created_at,'localtime') AS local_created,
                datetime(completed_at,'localtime') AS local_completed
                FROM exam_session WHERE (? OR archived_at IS NULL) ORDER BY id DESC""", (include_archived,)).fetchall():
            sid = row["id"]
            if is_practice(db,sid):
                continue
            report = _mastery_report(db, sid)
            population = db.execute("SELECT count(DISTINCT question_id) FROM exam_question WHERE session_id=?", (sid,)).fetchone()[0]
            answered = db.execute("SELECT count(*) FROM attempt WHERE session_id=?", (sid,)).fetchone()[0]
            result.append({"id": sid, "name": row["name"], "archived": row["archived_at"] is not None, "source_session_id": row["source_session_id"], "created": row["local_created"],
                "completed": row["local_completed"],
                "population": report["population"] if report is not None else population,
                "answered": answered,
                "mastered": report["mastered"] if report is not None else None,
                "outcome": report["outcome"] if report is not None else None})
        return result


def review_session(path, source=None, *, outstanding=False, name=None, retention_at=None, retention_policy=RetentionPolicy(), weak=False, due=False):
    """Create a new adaptive session from a completed source's snapshots."""
    from .mastery import Policy
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if source is None:
            row = next((r for r in db.execute("SELECT id FROM exam_session WHERE completed_at IS NOT NULL AND archived_at IS NULL ORDER BY completed_at DESC,id DESC") if not is_practice(db,r[0])),None)
            if row is None:
                raise ValueError("No completed examination")
            source = row[0]
        if _require(db, source)["completed_at"] is None:
            raise ValueError("Review requires a completed examination; use resume instead")
        questions, wider = review_population(db, source)
        if not questions:
            raise ValueError("Source examination has no questions")
        if weak or due:
            if outstanding:
                raise ValueError('Use either outstanding or focused review')
            ranked = focused_ids(db, (q.id for q in questions),
                retention_at or datetime.now(timezone.utc), retention_policy, weak=weak, due=due)
            if not ranked:
                raise NoEligibleQuestions('No eligible weak or due questions in source examination')
            by_revision = {q.id: q for q in questions}
            wider = wider + [q for q in questions if q.id not in ranked]
            questions = [by_revision[qid] for qid in ranked]
        if outstanding:
            # Keep excluded mastered source questions available as spacing filler.
            remaining = []
            due = due_reviews(db, (q.id for q in questions),
                              retention_at or datetime.now(timezone.utc), retention_policy)
            for q in questions:
                state = db.execute("SELECT status FROM question_mastery WHERE question_id=?", (q.id,)).fetchone()
                if state is not None and state["status"] == "mastered" and q.id not in due:
                    wider.append(q)
                else:
                    remaining.append(q)
            questions = remaining
            if not questions:
                raise ValueError("No outstanding questions in source examination")
        from .retention_selection import selection_weights, weighted_sample
        weights = selection_weights(db, (q.id for q in questions),
                                    retention_at or datetime.now(timezone.utc), retention_policy)
        eligible = [[q.id, weights[q.id]] for q in questions]
        questions = weighted_sample(questions, len(questions), weights, random, key=lambda q: q.id)
        label,key = _name(name)
        sid = db.execute("INSERT INTO exam_session(source_session_id,name,name_key) VALUES (?,?,?)", (source,label,key)).lastrowid
        telemetry = {'version': 1, 'at': (retention_at or datetime.now(timezone.utc)).isoformat(),
                     'mode': 'weighted-review', 'weak': weak, 'due': due,
                     'outstanding': outstanding, 'eligible': eligible,
                     'selected': [q.id for q in questions]}
        db.execute('UPDATE exam_session SET selection_telemetry=? WHERE id=?',
                   (json.dumps(telemetry), sid))
        mastery_store.configure(db, sid, mastery_store.session_policy(db, source) or Policy())
        session_scope._inherit(db, source, sid)
        scheduler.configure(db, sid, questions, wider, True, focused=weak or due or outstanding)
        scheduler.schedule(db, sid)
        return sid


def review_root(db, source):
    """Resolve historical review chains without modifying their records."""
    seen = set()
    while source not in seen:
        seen.add(source)
        parent = _require(db, source)["source_session_id"]
        if parent is None:
            return source
        source = parent
    raise ValueError("Cyclic review lineage")


def review_population(db, source):
    """Return original initial and wider snapshots for a source session."""
    source = review_root(db, source)
    adaptive = db.execute("SELECT 1 FROM adaptive_exam WHERE session_id=?", (source,)).fetchone()
    wider = []
    if adaptive:
        rows = db.execute("SELECT initial,snapshot FROM adaptive_candidate WHERE session_id=? ORDER BY ordinal", (source,)).fetchall()
        questions = [_decode(r["snapshot"]) for r in rows if r["initial"]]
        wider = [_decode(r["snapshot"]) for r in rows if not r["initial"]]
    else:
        questions = []
        seen = set()
        for row in db.execute("SELECT question_id,snapshot FROM exam_question WHERE session_id=? ORDER BY position", (source,)):
            if row["question_id"] not in seen:
                questions.append(_decode(row["snapshot"]))
                seen.add(row["question_id"])
    return questions, wider
