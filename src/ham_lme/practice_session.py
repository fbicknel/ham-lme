"""Practice launch, persistence and key-free learner presentation."""
from contextlib import closing
from dataclasses import asdict, dataclass, replace
from datetime import date
import json
import math
from random import SystemRandom
import time

from .practice_definition import MAX_SECONDS, MAX_SNAPSHOT_BYTES, OVERRIDABLE
from .scoped_learning import _snapshot

from . import mastery_store, session_scope, practice_profile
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


def _settings(definition, overrides):
    if overrides is None:
        overrides={}
    if not isinstance(overrides,dict) or len(overrides)>len(OVERRIDABLE):
        raise ValueError("Invalid Practice overrides")
    if any(k not in OVERRIDABLE or k not in definition["allow_overrides"] for k in overrides):
        raise ValueError("Practice setting override is not permitted")
    options={k:overrides.get(k,definition[k]) for k in OVERRIDABLE}
    if any(type(options[k]) is not bool for k in ("shuffle_questions","shuffle_answers")):
        raise ValueError("Expected boolean shuffle setting")
    seconds=options["time_limit_seconds"]
    if seconds is not None and (type(seconds) is not int or not 1<=seconds<=MAX_SECONDS):
        raise ValueError("Invalid Practice time limit")
    return options


def _now():
    value=time.time()
    if not math.isfinite(value) or not 0<=value<253402300800:
        raise ValueError("Invalid system clock")
    return value


def _launch(path,definition_id,*,overrides=None,as_of=None,fixed_legacy=False):
    """Freeze exact population, displayed order and effective options atomically.

    The date parameter is an internal catalog/testing seam, not a learner option.
    Generated sampling is uniform over distinct current revisions, never weighted
    by mastery. Fixed definitions fail closed on lost membership.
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
        if d.get("version")!=1:
            raise ValueError("Unsupported Practice definition")
        options=_settings(d,overrides)
        if fixed_legacy and (row["population_kind"]!="fixed" or options["time_limit_seconds"] is not None):
            raise ValueError("Expected fixed untimed Practice")
        memberships=eligible_memberships(db,row["program_code"],d["qualifications"],
                                        as_of=day,synthetic=d["synthetic"])
        rng=SystemRandom()
        profile_provenance=None
        if row["population_kind"]=="fixed":
            if any(not set(ids)<=set(memberships[code]) for code,ids in d["fixed_memberships"].items()):
                raise ValueError("Fixed Practice population is no longer eligible")
            questions=[_decode(json.dumps(q)) for q in d["fixed_questions"]]
            selected_memberships=d["fixed_memberships"]
            if options["shuffle_questions"]:
                rng.shuffle(questions)
            if options["shuffle_answers"]:
                for i,q in enumerate(questions):
                    safe=db.execute("SELECT shuffle_safe FROM question WHERE id=?",(q.id,)).fetchone()
                    if d["fixed_shuffle_safe"][str(q.id)] and safe and safe[0]:
                        choices=list(q.choices)
                        rng.shuffle(choices)
                        questions[i]=replace(q,choices=tuple(choices))
        else:
            population=sorted({qid for ids in memberships.values() for qid in ids})
            if row["question_count"]>len(population):
                raise ValueError("Generated Practice population is smaller than required count")
            if d.get("profile") is not None:
                buckets=practice_profile.resolve(db,row["program_code"],d["qualifications"],day,d["synthetic"],d["profile"])
                chosen,records=practice_profile.sample(buckets,rng)
                profile_provenance={"reference":d["profile"]["reference"],"authority":"administrator-profile",
                                    "sources":records}
                if options["shuffle_questions"]:
                    rng.shuffle(chosen)
            else:
                chosen=rng.sample(population,row["question_count"])
            if not options["shuffle_questions"]:
                chosen.sort()
            selected=set(chosen)
            selected_memberships={code:[qid for qid in ids if qid in selected] for code,ids in memberships.items()}
            questions=[]
            size=0
            for qid in chosen:
                q=_snapshot(db,qid,memberships,rng,options["shuffle_answers"])
                size+=len(json.dumps(asdict(q)).encode("utf-8"))
                if size>MAX_SNAPSHOT_BYTES:
                    raise ValueError("Practice population exceeds snapshot size limit")
                questions.append(q)
        ids={q.id for q in questions}
        if (len(questions)!=row["question_count"] or len(ids)!=len(questions)
                or ids!={qid for members in selected_memberships.values() for qid in members}):
            raise ValueError("Invalid Practice population")
        if sum(len(json.dumps(asdict(q)).encode("utf-8")) for q in questions)>MAX_SNAPSHOT_BYTES:
            raise ValueError("Practice population exceeds snapshot size limit")
        sid=_create_session(db,questions)
        db.execute("INSERT INTO practice_session VALUES (?,?)",(sid,definition_id))
        scope={"program":row["program_code"],"qualifications":d["qualifications"],
            "memberships":selected_memberships,"as_of":day,"synthetic":d["synthetic"]}
        if profile_provenance is not None:
            scope["practice_profile"]=profile_provenance
        session_scope._save(db,sid,scope)
        if not fixed_legacy:
            db.execute("INSERT INTO practice_launch VALUES (?,?,?,?,?)",(sid,
                int(options["shuffle_questions"]),int(options["shuffle_answers"]),
                options["time_limit_seconds"],_now()))
        return sid


def start(path,definition_id,*,overrides=None):
    """Start one Practice sitting under the administrator's options."""
    return _launch(path,definition_id,overrides=overrides)


def _start_fixed(path,definition_id,*,as_of=None):
    # Compatibility for schema-30 tests; current schema uses the same launch
    # settings as start(). The historical migration fixture lacks the table.
    with closing(connect(path)) as db:
        current=db.execute("SELECT 1 FROM sqlite_master WHERE name='practice_launch' AND type='table'").fetchone()
    return _launch(path,definition_id,as_of=as_of,fixed_legacy=not current)


def _launch_settings(db,sid):
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='practice_launch' AND type='table'").fetchone() is None:
        return None
    row=db.execute("SELECT * FROM practice_launch WHERE session_id=?",(sid,)).fetchone()
    if row is None:
        raise ValueError("Missing Practice launch settings")
    return row


def _deadline(settings):
    if settings is None or settings["time_limit_seconds"] is None:
        return None
    return settings["started_at"]+settings["time_limit_seconds"]


def _expire(db,sid,session,settings):
    deadline=_deadline(settings)
    if session["completed_at"] is None and deadline is not None:
        now=_now()
        # A wall-clock regression before the start cannot extend a sitting.
        if now<settings["started_at"] or now>=deadline:
            db.execute("UPDATE exam_session SET completed_at=CURRENT_TIMESTAMP WHERE id=?",(sid,))
            return True
    return False


def status(path,sid):
    """Refresh timeout and return key-free progress for an internal Practice sitting."""
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        session=_require(db,sid)
        settings=_launch_settings(db,sid)
        _expire(db,sid,session,settings)
        session=_require(db,sid)
        total=db.execute("SELECT count(*) FROM exam_question WHERE session_id=?",(sid,)).fetchone()[0]
        answered=db.execute("SELECT count(*) FROM attempt WHERE session_id=?",(sid,)).fetchone()[0]
        completed=session["completed_at"] is not None
        return {"id":sid,"definition_id":session["definition_id"],"total":total,"answered":answered,
                "completed":completed,"outcome":("completed" if answered==total else "expired") if completed else None,
                "shuffle_questions":bool(settings["shuffle_questions"]) if settings else False,
                "shuffle_answers":bool(settings["shuffle_answers"]) if settings else False,
                "time_limit_seconds":settings["time_limit_seconds"] if settings else None,
                "deadline":_deadline(settings),"started_at":settings["started_at"] if settings else None}


def next_question(path,sid):
    """Internal presentation snapshot, including keys; never a client API."""
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        session=_require(db,sid)
        if session["completed_at"] is not None or _expire(db,sid,session,_launch_settings(db,sid)):
            return None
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
        settings=_launch_settings(db,sid)
        if _expire(db,sid,session,settings):
            db.commit()
            raise ValueError("Practice time limit expired")
        row=_next(db,sid)
        if session["completed_at"] is not None or row is None or row["position"]!=position:
            raise ValueError("Question is not the next unanswered Practice question")
        question=_decode(row["snapshot"])
        result=_score(question,response)
        # Block either outcome uniformly: otherwise the rejection itself
        # would disclose correctness before the examination is complete.
        # The overlap check and write share the same immediate transaction.
        if db.execute("""SELECT 1 FROM adaptive_candidate c
            JOIN exam_session s ON s.id=c.session_id
            WHERE c.question_id=? AND s.completed_at IS NULL LIMIT 1""",(question.id,)).fetchone():
            raise ValueError("Finish or discard overlapping unfinished adaptive Learning before recording Practice evidence")
        if _expire(db,sid,session,settings):
            db.commit()
            raise ValueError("Practice time limit expired")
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


def _read_attempt(q,row):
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
    return scored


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
            scored=_read_attempt(q,row)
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


@dataclass(frozen=True)
class LearnerQuestion:
    id: int
    wording: str
    choices: tuple[str,...]
    kind: str
    figure: str | None


def learner_question(path,sid):
    """Expose only displayed wording/choices, not original IDs or the key."""
    pending=next_question(path,sid)
    if pending is None:
        return None
    position,q=pending
    return position,LearnerQuestion(q.id,q.wording,tuple(c[1] for c in q.choices),
        q.key.kind if isinstance(q,SessionChoice) else SINGLE_CHOICE,q.figure)


def list_sittings(path, *, include_archived=False):
    """Global retained Practice history; materialize expired deadlines first."""
    with closing(connect(path)) as db,db:
        db.execute("BEGIN IMMEDIATE")
        for row in db.execute("""SELECT s.id FROM exam_session s JOIN practice_session p
            ON p.session_id=s.id WHERE s.completed_at IS NULL""").fetchall():
            sid=row["id"]
            _expire(db,sid,_require(db,sid),_launch_settings(db,sid))
        return [dict(r) for r in db.execute("""SELECT s.id,p.definition_id,d.label,d.program_code,
            s.created_at,s.completed_at,s.archived_at,d.question_count AS total,
            (SELECT count(*) FROM attempt a WHERE a.session_id=s.id) AS answered
            FROM practice_session p JOIN exam_session s ON s.id=p.session_id
            JOIN practice_definition d ON d.id=p.definition_id
            WHERE (? OR s.archived_at IS NULL) ORDER BY s.id DESC""",(int(include_archived),))]


def results(path,sid):
    """Key-free final outcomes; never expose correctness during a live sitting."""
    with closing(connect(path)) as db,db:
        db.execute("BEGIN IMMEDIATE")
        row=_require(db,sid)
        _expire(db,sid,row,_launch_settings(db,sid))
        if _require(db,sid)["completed_at"] is None:
            raise ValueError("Practice results are available only after completion or expiry")
        rows=[r[0] for r in db.execute("""SELECT a.correct FROM exam_question q
            LEFT JOIN attempt a ON a.session_id=q.session_id AND a.position=q.position
            WHERE q.session_id=? ORDER BY q.position""",(sid,))]
        return {"id":sid,"total":len(rows),"correct":rows.count(1),
                "incorrect":rows.count(0),"unanswered":rows.count(None),
                "outcome":"expired" if None in rows else "completed",
                "questions":tuple("unanswered" if v is None else "correct" if v else "incorrect" for v in rows)}


@dataclass(frozen=True)
class ReviewQuestion:
    question: LearnerQuestion
    selected: tuple[int,...]
    correct_positions: tuple[int,...]
    outcome: str


def review_question(path,sid,position):
    """Read one frozen presentation only after the sitting has ended."""
    if type(position) is not int or not 0<=position<10000:
        raise ValueError("Invalid Practice review position")
    with closing(connect(path)) as db,db:
        db.execute("BEGIN IMMEDIATE")
        sitting=_require(db,sid)
        _expire(db,sid,sitting,_launch_settings(db,sid))
        if _require(db,sid)["completed_at"] is None:
            raise ValueError("Practice review is available only after completion or expiry")
        row=db.execute("""SELECT q.snapshot,a.session_id AS answered_session,
            a.displayed_choice,a.original_choice,a.confidence,a.correct,
            t.displayed_positions,t.original_ids
            FROM exam_question q LEFT JOIN attempt a
                ON a.session_id=q.session_id AND a.position=q.position
            LEFT JOIN typed_attempt t ON t.session_id=q.session_id AND t.position=q.position
            WHERE q.session_id=? AND q.position=?""",(sid,position)).fetchone()
        if row is None:
            raise ValueError("Unknown Practice review position")
        q=_decode(row["snapshot"])
        key=q.key if isinstance(q,SessionChoice) else ChoiceKey(SINGLE_CHOICE,(q.correct_choice,))
        correct=tuple(i for i,c in enumerate(q.choices,1) if c[0] in key.correct_ids)
        selected=()
        outcome="unanswered"
        if row["answered_session"] is not None:
            attempt=_read_attempt(q,row)
            selected=attempt.displayed_positions
            outcome="correct" if attempt.correct else "incorrect"
        return ReviewQuestion(LearnerQuestion(q.id,q.wording,tuple(c[1] for c in q.choices),
            key.kind,q.figure),selected,correct,outcome)


def archive(path,sid,*,archived=True):
    """Hide or restore completed sittings without changing learner evidence."""
    if type(archived) is not bool:
        raise ValueError("Invalid archive option")
    with closing(connect(path)) as db,db:
        db.execute("BEGIN IMMEDIATE")
        row=_require(db,sid)
        _expire(db,sid,row,_launch_settings(db,sid))
        if _require(db,sid)["completed_at"] is None:
            raise ValueError("Complete or let the Practice sitting expire before archiving")
        if archived:
            db.execute("UPDATE exam_session SET archived_at=COALESCE(archived_at,CURRENT_TIMESTAMP) WHERE id=?",(sid,))
        else:
            db.execute("UPDATE exam_session SET archived_at=NULL WHERE id=?",(sid,))
