"""Internal fixed Practice persistence; no terminal/CLI delivery in this slice."""
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import date
import json
import math
from random import SystemRandom

from . import mastery_store, session_scope
from .answer_formats import ChoiceKey, ChoiceResponse, SINGLE_CHOICE, evaluate_choice
from .catalog import eligible_memberships
from .database import connect
from .question_presentation import SessionChoice
from .session import _create_session, _decode, _next


@dataclass(frozen=True)
class PracticeAttempt:
    question_id: int
    displayed_positions: tuple[int,...]
    original_ids: tuple[str,...]
    correct: bool
    confidence: None = None


def _require(db,sid):
    if type(sid) is not int or not 0<sid<=2**63-1:
        raise ValueError("Invalid Practice session ID")
    row=db.execute("""SELECT s.*,p.definition_id FROM practice_session p
        JOIN exam_session s ON s.id=p.session_id WHERE p.session_id=?""",(sid,)).fetchone()
    if row is None:
        raise ValueError("Unknown Practice session")
    return row


def _start_fixed(path,definition_id,*,as_of=None):
    """Internal persistence entry; generated/timed/override delivery follows later.

    Fail closed if any frozen membership is no longer eligible. Never substitute
    a revised question silently. Fixed snapshots preserve exact content.
    """
    if type(definition_id) is not int or not 0<definition_id<=2**63-1:
        raise ValueError("Invalid Practice definition ID")
    day=date.today().isoformat() if as_of is None else date.fromisoformat(as_of).isoformat()
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row=db.execute("SELECT * FROM practice_definition WHERE id=?",(definition_id,)).fetchone()
        if row is None:
            raise ValueError("Unknown Practice definition")
        d=json.loads(row["snapshot"])
        if row["population_kind"]!="fixed" or d["time_limit_seconds"] is not None:
            raise ValueError("Generated or timed Practice delivery is not implemented")
        memberships=eligible_memberships(db,row["program_code"],d["qualifications"],
                                        as_of=day,synthetic=d["synthetic"])
        if any(not set(ids)<=set(memberships[code]) for code,ids in d["fixed_memberships"].items()):
            raise ValueError("Fixed Practice population is no longer eligible")
        questions=[_decode(json.dumps(q)) for q in d["fixed_questions"]]
        if len(questions)!=row["question_count"] or len({q.id for q in questions})!=len(questions):
            raise ValueError("Invalid fixed Practice population")
        rng=SystemRandom()
        if d["shuffle_questions"]:
            rng.shuffle(questions)
        if d["shuffle_answers"]:
            for i,q in enumerate(questions):
                if d["fixed_shuffle_safe"][str(q.id)]:
                    choices=list(q.choices)
                    rng.shuffle(choices)
                    questions[i]=replace(q,choices=tuple(choices))
        sid=_create_session(db,questions)
        db.execute("INSERT INTO practice_session VALUES (?,?)",(sid,definition_id))
        session_scope._save(db,sid,{"program":row["program_code"],"qualifications":d["qualifications"],
            "memberships":d["fixed_memberships"],"as_of":day,"synthetic":d["synthetic"]})
        return sid


def next_question(path,sid):
    """Internal presentation snapshot, including keys; never a client API."""
    with closing(connect(path)) as db:
        _require(db,sid)
        row=_next(db,sid)
        return (row["position"],_decode(row["snapshot"])) if row else None


def _score(question,response):
    key=question.key if isinstance(question,SessionChoice) else ChoiceKey(SINGLE_CHOICE,(question.correct_choice,))
    result=evaluate_choice(key,tuple(c[0] for c in question.choices),response)
    return PracticeAttempt(question.id,result.displayed_positions,result.original_ids,result.correct)


def submit(path,sid,position,response,elapsed_seconds,*,timing_quality="measured"):
    if type(position) is not int or position<0:
        raise ValueError("Invalid Practice position")
    if type(elapsed_seconds) not in (int,float) or not math.isfinite(elapsed_seconds) or elapsed_seconds<0:
        raise ValueError("Invalid elapsed time")
    if timing_quality not in ("unknown","measured","interrupted"):
        raise ValueError("Invalid timing quality")
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        session=_require(db,sid)
        row=_next(db,sid)
        if session["completed_at"] is not None or row is None or row["position"]!=position:
            raise ValueError("Question is not the next unanswered Practice question")
        question=_decode(row["snapshot"])
        result=_score(question,response)
        # Avoid invalidating an in-progress adaptive session's spacing and
        # retained session-local mastery state. No cross-category race: the
        # overlap check and write share the same immediate transaction.
        if not result.correct and db.execute("""SELECT 1 FROM adaptive_candidate c
            JOIN exam_session s ON s.id=c.session_id
            WHERE c.question_id=? AND s.completed_at IS NULL LIMIT 1""",(question.id,)).fetchone():
            raise ValueError("Finish or discard overlapping unfinished adaptive Learning before recording incorrect Practice evidence")
        typed=isinstance(question,SessionChoice)
        db.execute("""INSERT INTO attempt
            (session_id,position,displayed_choice,original_choice,confidence,correct,elapsed_seconds,timing_quality)
            VALUES (?,?,?,?,NULL,?,?,?)""",(sid,position,
            None if typed else "ABCD"[result.displayed_positions[0]-1],
            None if typed else result.original_ids[0],int(result.correct),elapsed_seconds,timing_quality))
        if typed:
            db.execute("INSERT INTO typed_attempt VALUES (?,?,?,?)",(sid,position,
                json.dumps(result.displayed_positions),json.dumps(result.original_ids)))
        mastery_store.rebuild(db,question.id)
        if _next(db,sid) is None:
            db.execute("UPDATE exam_session SET completed_at=CURRENT_TIMESTAMP WHERE id=?",(sid,))
        return result


def load_attempts(path,sid):
    with closing(connect(path)) as db:
        db.execute("BEGIN")
        _require(db,sid)
        result=[]
        for row in db.execute("""SELECT a.*,q.snapshot,t.displayed_positions,t.original_ids
            FROM attempt a JOIN exam_question q ON q.session_id=a.session_id AND q.position=a.position
            LEFT JOIN typed_attempt t ON t.session_id=a.session_id AND t.position=a.position
            WHERE a.session_id=? ORDER BY a.position""",(sid,)):
            q=_decode(row["snapshot"])
            if isinstance(q,SessionChoice):
                positions=tuple(json.loads(row["displayed_positions"]))
                originals=tuple(json.loads(row["original_ids"]))
            else:
                positions=("ABCD".index(row["displayed_choice"])+1,)
                originals=(row["original_choice"],)
            scored=_score(q,ChoiceResponse(positions))
            if (row["confidence"] is not None or scored.displayed_positions!=positions
                    or scored.original_ids!=originals or scored.correct!=bool(row["correct"])):
                raise ValueError("Inconsistent Practice attempt evidence")
            result.append(scored)
        return result


def discard(path,sid):
    """Remove a Practice sitting and replay surviving common learner evidence."""
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        _require(db,sid)
        ids=[r[0] for r in db.execute("""SELECT DISTINCT q.question_id FROM exam_question q
            JOIN attempt a ON a.session_id=q.session_id AND a.position=q.position
            WHERE q.session_id=?""",(sid,))]
        # Do not rewrite active adaptive chains while removing earlier evidence.
        for qid in ids:
            if db.execute("""SELECT 1 FROM adaptive_candidate c JOIN exam_session s ON s.id=c.session_id
                WHERE c.question_id=? AND s.completed_at IS NULL LIMIT 1""",(qid,)).fetchone():
                raise ValueError("Finish or discard overlapping unfinished adaptive Learning before discarding Practice")
        db.execute("DELETE FROM attempt WHERE session_id=?",(sid,))
        db.execute("DELETE FROM exam_question WHERE session_id=?",(sid,))
        db.execute("DELETE FROM exam_session WHERE id=?",(sid,))
        for qid in ids:
            mastery_store.rebuild(db,qid,reconcile=True)
