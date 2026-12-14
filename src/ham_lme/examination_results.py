"""Read-only completed examination evidence, shared by Learning and Practice."""
from contextlib import closing
from dataclasses import dataclass
import json

from .database import connect
from .session_scope import _stored
from .terminal_text import safe_text
from .exam_category import is_practice
from .question_presentation import SessionChoice
from .session import _decode, _decode_attempt
from .practice_session import _read_attempt


@dataclass(frozen=True)
class Presentation:
    position: int | None
    question: object
    selected: tuple[int,...]
    correct_positions: tuple[int,...]
    correct: bool | None
    confidence: str | None
    mastery: str | None
    assisted: bool


@dataclass(frozen=True)
class QuestionResult:
    question_id: int
    initial: bool
    presentations: tuple[Presentation,...]

    @property
    def outcome(self):
        answers={p.correct for p in self.presentations if p.correct is not None}
        return ("mixed" if len(answers)==2 else "correct" if answers=={True}
                else "incorrect" if answers=={False} else "unanswered")

    @property
    def mastery(self):
        return next((p.mastery for p in reversed(self.presentations) if p.mastery is not None),None)


@dataclass(frozen=True)
class SourcePublication:
    source_id: int
    namespace: str
    publication_id: int
    revision: str
    count: int


@dataclass(frozen=True)
class PracticeProfile:
    reference: str
    as_of: str
    sources: tuple[SourcePublication, ...]


def _practice_profile(db, sid):
    """Use only the launch snapshot within the results read transaction."""
    scope = _stored(db, sid)
    if not scope or not scope.get("practice_profile"):
        return None
    profile = scope["practice_profile"]
    sources = tuple(
        SourcePublication(item["source_id"], item["namespace"], item["publication_id"],
                          item["revision"], item["count"])
        for item in profile["sources"]
    )
    return PracticeProfile(profile["reference"], scope["as_of"], sources)


@dataclass(frozen=True)
class Results:
    sid: int
    category: str
    name: str | None
    completed_at: str
    source_session_id: int | None
    questions: tuple[QuestionResult,...]
    final_mastery: dict | None
    profile: PracticeProfile | None = None
    adaptive: bool = False

    @property
    def presentations(self):
        return tuple(p for q in self.questions for p in q.presentations if p.position is not None)


def read(path,sid):
    """Inspect a retained completed sitting; never expire or mutate it here.

    Historical mastery is the retained per-presentation adaptive event, not
    today's global projection. Conventional and Practice have no such event.
    """
    if type(sid) is not int or not 0<sid<=2**63-1:
        raise ValueError("Invalid examination ID")
    with closing(connect(path)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        row=db.execute("SELECT * FROM exam_session WHERE id=?",(sid,)).fetchone()
        if row is None or row["completed_at"] is None:
            raise ValueError("Results require a completed or expired examination")
        category="Practice" if is_practice(db,sid) else "Learning"
        adaptive=db.execute("SELECT final_report FROM adaptive_exam WHERE session_id=?",(sid,)).fetchone()
        final=json.loads(adaptive[0]) if adaptive and adaptive[0] else None
        initial={}
        grouped={}
        if adaptive:
            for c in db.execute("SELECT question_id,initial,snapshot FROM adaptive_candidate WHERE session_id=? ORDER BY ordinal,question_id",(sid,)):
                initial[c["question_id"]]=bool(c["initial"])
                if c["initial"]:
                    grouped[c["question_id"]]=[]
        for a in db.execute("""SELECT q.position,q.question_id,q.snapshot,
            a.session_id AS answered_session,a.displayed_choice,a.original_choice,a.confidence,a.correct,
            t.displayed_positions,t.original_ids,e.status AS mastery,
            EXISTS(SELECT 1 FROM instructional_access i WHERE i.session_id=q.session_id
                AND i.position=q.position AND i.phase='before') AS assisted
            FROM exam_question q LEFT JOIN attempt a ON a.session_id=q.session_id AND a.position=q.position
            LEFT JOIN typed_attempt t ON t.session_id=q.session_id AND t.position=q.position
            LEFT JOIN mastery_event e ON e.session_id=q.session_id AND e.position=q.position
            WHERE q.session_id=? ORDER BY q.position""",(sid,)):
            q=_decode(a["snapshot"])
            correct_ids=q.key.correct_ids if isinstance(q,SessionChoice) else (q.correct_choice,)
            correct=tuple(i for i,c in enumerate(q.choices,1) if c[0] in correct_ids)
            selected=()
            if a["answered_session"] is not None:
                if category=="Practice":
                    selected=_read_attempt(q,a).displayed_positions
                else:
                    attempt=_decode_attempt(db,a,sid)
                    selected=attempt.displayed_positions if isinstance(q,SessionChoice) else ("ABCD".index(attempt.displayed_choice)+1,)
            grouped.setdefault(q.id,[]).append(Presentation(a["position"],q,selected,correct,
                bool(a["correct"]) if a["answered_session"] is not None else None,
                a["confidence"],a["mastery"],bool(a["assisted"])))
        # Initial obligations without a presentation are distinct from displayed
        # but unanswered questions; preserve the original candidate snapshot.
        for qid,items in grouped.items():
            if not items:
                snap=db.execute("SELECT snapshot FROM adaptive_candidate WHERE session_id=? AND question_id=?",(sid,qid)).fetchone()[0]
                q=_decode(snap)
                keys=q.key.correct_ids if isinstance(q,SessionChoice) else (q.correct_choice,)
                items.append(Presentation(None,q,(),tuple(i for i,c in enumerate(q.choices,1) if c[0] in keys),None,None,None,False))
        return Results(sid,category,row["name"],row["completed_at"],row["source_session_id"],
            tuple(QuestionResult(qid,initial.get(qid,not adaptive),tuple(items)) for qid,items in grouped.items()),final,
            _practice_profile(db, sid) if category == "Practice" else None,
            adaptive=adaptive is not None)


def summary_lines(r):
    attempts=r.presentations
    correct=sum(p.correct is True for p in attempts)
    incorrect=sum(p.correct is False for p in attempts)
    unanswered=sum(p.correct is None for p in attempts)
    total=len(attempts)
    outcome="Expired" if r.category=="Practice" and unanswered else "Completed"
    lines=[f"{r.category} Exam #{r.sid} — {outcome}"]
    if r.name:
        lines.append(r.name)
    if r.source_session_id is not None:
        lines.append(f"Review of examination #{r.source_session_id}")
    lines.append(f"Score: {correct}/{total} ({100*correct/total if total else 0:.1f}%)")
    lines.append(f"Correct: {correct}  Incorrect: {incorrect}  Unanswered: {unanswered}")
    lines.append(f"Distinct questions: {len(r.questions)} | Presentations: {total} | Answers: {correct+incorrect}")
    lines.append(f"Initial population: {sum(q.initial for q in r.questions)} | Supplementary: {sum(not q.initial for q in r.questions)}")
    if r.category=="Learning":
        lines.append("Confidence: "+" | ".join(f"{c}: {sum(p.confidence==c for p in attempts)}" for c in "CREG"))
        if not r.adaptive:
            lines.append("Conventional exams do not record a mastery snapshot.")
        elif r.final_mastery is not None:
            m=r.final_mastery
            lines.append(f"Recorded completion mastery: {m['mastered']}/{m['population']} initial questions")
            if m.get("outcome"):
                lines.append("Adaptive outcome: "+str(m["outcome"]))
        else:
            lines.append("Completion mastery snapshot unavailable (not inferred from correctness).")
    lines.extend(["","QUESTION RESULTS", "+ correct / - incorrect / ~ mixed / . unanswered"])
    marks={"correct":"+","incorrect":"-","mixed":"~","unanswered":"."}
    for start in range(0,len(r.questions),20):
        group=r.questions[start:start+20]
        lines.append(f"{start+1}–{start+len(group)}: "+" ".join(marks[q.outcome] for q in group))
        if r.adaptive:
            mastery={"mastered":"M","reinforcing":"R","deferred":"D"}
            lines.append("Mastery: "+" ".join(mastery.get(q.mastery,"?") for q in group))
    if r.adaptive:
        lines.append("M mastered / R reinforcing / D deferred / ? unavailable (last retained adaptive event; not current global mastery).")
    elif r.category=="Practice":
        lines.append("Unanswered questions count toward the score denominator but create no learner evidence.")
        if r.profile is not None:
            profile = r.profile
            lines.extend(["", "PRACTICE SOURCES AT LAUNCH",
                          "Administrator-defined profile. Provider verification unavailable.",
                          "Reference: " + safe_text(profile.reference),
                          "Eligibility date: " + safe_text(profile.as_of)])
            for source in profile.sources:
                lines.append(f"Source #{source.source_id} | {safe_text(source.namespace)} | "
                             f"Revision {safe_text(source.revision)} | Publication #{source.publication_id} | "
                             f"Questions: {source.count}")
    return lines
