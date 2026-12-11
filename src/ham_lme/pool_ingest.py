"""Internal normalized source acquisition; no public exchange format."""
from contextlib import closing
from dataclasses import asdict, dataclass, replace
from datetime import date
from hashlib import sha256
import json

from .database import connect
from . import source_limits as limits
from .answer_formats import ChoiceKey, ChoiceResponse, evaluate_choice


@dataclass(frozen=True)
class QuestionRecord:
    source_question: str
    source_revision: str
    wording: str
    choices: tuple[tuple[str, str], ...]
    correct_choice: str
    source_reference: str
    shuffle_safe: bool = False
    status: str = "active"


@dataclass(frozen=True)
class ChoiceQuestionRecord:
    """Typed normalized record; legacy QuestionRecord remains unchanged."""
    source_question: str
    source_revision: str
    wording: str
    choices: tuple[tuple[str, str], ...]
    answer_kind: str
    correct_ids: tuple[str, ...]
    source_reference: str
    shuffle_safe: bool = False
    status: str = "active"


@dataclass(frozen=True)
class SourceRevision:
    source_namespace: str
    revision: str
    source: str
    questions: tuple[QuestionRecord | ChoiceQuestionRecord, ...]
    source_kind: str = "practice"
    divisible: bool = False
    effective_from: str | None = None
    effective_to: str | None = None


@dataclass(frozen=True)
class Assignment:
    program_code: str
    qualification_code: str
    # None means whole source; an explicit tuple means selected stable identities.
    questions: tuple[str, ...] | None = None
    authority: str = "local"


def _text(value, name, *, identifier=False):
    limits.check_text(value,name,identifier=identifier)


def _digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":")).encode("utf-8")).hexdigest()


def _content(q):
    if isinstance(q, ChoiceQuestionRecord):
        return (q.wording, q.choices, q.answer_kind, tuple(sorted(q.correct_ids)), q.shuffle_safe)
    return (q.wording, q.choices, q.correct_choice, q.shuffle_safe)


def _validate(source, source_bytes):
    if not isinstance(source, SourceRevision):
        raise ValueError("Expected normalized source revision")
    for field in ("revision", "source_namespace"):
        _text(getattr(source, field), field, identifier=True)
    _text(source.source, "source")
    if source.source_namespace.startswith("ncvec:"):
        raise ValueError("Use the NCVEC adapter for reserved radio sources")
    if source.source_kind not in ("official", "practice", "synthetic"):
        raise ValueError("Invalid source kind")
    if type(source.divisible) is not bool:
        raise ValueError("Invalid divisibility")
    for value in (source.effective_from, source.effective_to):
        if value is not None and (not isinstance(value, str)
                or date.fromisoformat(value).isoformat() != value):
            raise ValueError("Expected ISO effective dates")
    if not isinstance(source_bytes, bytes) or not source_bytes or len(source_bytes)>limits.MAX_SOURCE_BYTES:
        raise ValueError("Source bytes are required and must fit the size limit")
    if not isinstance(source.questions, tuple) or not source.questions:
        raise ValueError("Empty or invalid question population")
    if len(source.questions)>limits.MAX_QUESTIONS:
        raise ValueError("Source question count limit exceeded")
    seen = set()
    total=0
    text_total=0
    for q in source.questions:
        text_total+=_validate_question(q)
        if text_total>limits.MAX_NORMALIZED_BYTES:
            raise ValueError("Source normalized text byte limit exceeded")
        total+=len(q.choices)
        if total>limits.MAX_ROWS:
            raise ValueError("Source choice row count limit exceeded")
        if q.source_question in seen:
            raise ValueError("Duplicate source question in revision")
        seen.add(q.source_question)


def _validate_question(q):
    """Shared normalized-question validation used by adapters and installer."""
    if not isinstance(q, (QuestionRecord, ChoiceQuestionRecord)):
        raise ValueError("Unsupported question record")
    for field in ("source_question", "source_revision"):
        _text(getattr(q, field), field, identifier=True)
    _text(q.wording, "wording")
    _text(q.source_reference, "source reference")
    if q.status not in ("active", "deprecated", "retired", "archived"):
        raise ValueError("Invalid provider lifecycle status")
    if (not isinstance(q.choices, tuple)
            or any(not isinstance(c, tuple) or len(c) != 2 for c in q.choices)):
        raise ValueError("Invalid choice representation")
    if len(q.choices)>limits.MAX_CHOICES:
        raise ValueError("Question choice count limit exceeded")
    for identity, wording in q.choices:
        _text(identity,"choice identity",identifier=True)
        _text(wording, "choice wording")
    size=sum(limits.text_bytes(v) for v in (q.source_question,q.source_revision,
        q.wording,q.source_reference,q.status))
    size+=sum(limits.text_bytes(identity)+limits.text_bytes(wording) for identity,wording in q.choices)
    if size>limits.MAX_QUESTION_BYTES:
        raise ValueError("Question text byte limit exceeded")
    if type(q.shuffle_safe) is not bool:
        raise ValueError("Invalid shuffle policy")
    if isinstance(q, ChoiceQuestionRecord):
        key = ChoiceKey(q.answer_kind, q.correct_ids)
        ids = tuple(c[0] for c in q.choices)
        positions = tuple(i for i,c in enumerate(ids,1) if c in key.correct_ids)
        evaluate_choice(key, ids, ChoiceResponse(positions))
        size+=limits.text_bytes(q.answer_kind)+sum(limits.text_bytes(v) for v in q.correct_ids)
    elif (tuple(c[0] for c in q.choices) != tuple("ABCD")
          or q.correct_choice not in tuple("ABCD")):
        raise ValueError("Current legacy storage requires four labeled choices and a correct choice")
    else:
        size+=limits.text_bytes(q.correct_choice)
    if size>limits.MAX_QUESTION_BYTES:
        raise ValueError("Question text byte limit exceeded")
    return size


def _manifest(source):
    data = asdict(source)
    for q in data["questions"]:
        if "correct_ids" in q:
            q["correct_ids"] = sorted(q["correct_ids"])
    data["questions"] = sorted(data["questions"], key=lambda q: q["source_question"])
    return _digest(data)


def _question_id(db, source_id, q, pid):
    key = (source_id, q.source_question, q.source_revision)
    existing = db.execute("""
        SELECT q.id,q.wording,q.correct_choice,q.shuffle_safe,q.withdrawn,q.figure,v.checksum
        FROM source_question_revision s JOIN question q ON q.id=s.question_id
        LEFT JOIN question_provenance v ON v.question_id=q.id
        WHERE s.source_id=? AND s.source_question=? AND s.source_revision=?
    """, key).fetchone()
    fingerprint = _digest(_content(q))
    if existing is not None:
        if existing["correct_choice"] is None:
            typed = db.execute("SELECT answer_kind,choices,correct_ids FROM typed_question_content WHERE question_id=?",
                               (existing["id"],)).fetchone()
            if typed is None:
                raise ValueError("Missing typed question content")
            choices = tuple(tuple(c) for c in json.loads(typed["choices"]))
            content = (existing["wording"], choices, typed["answer_kind"],
                       tuple(sorted(json.loads(typed["correct_ids"]))), bool(existing["shuffle_safe"]))
        else:
            choices = tuple(tuple(row) for row in db.execute(
                "SELECT letter,wording FROM choice WHERE question_id=? ORDER BY letter",
                (existing["id"],)))
            content = (existing["wording"], choices, existing["correct_choice"],
                       bool(existing["shuffle_safe"]))
        if (existing["withdrawn"] or existing["figure"] is not None
                or content != _content(q) or existing["checksum"] != fingerprint):
            raise ValueError("Conflicting source question revision: " + q.source_question)
        return existing["id"]
    db.execute("INSERT OR IGNORE INTO source_question VALUES (?,?)", key[:2])
    typed = isinstance(q, ChoiceQuestionRecord)
    qid = db.execute("""
        INSERT INTO question(pool_id,official_id,wording,correct_choice,shuffle_safe)
        VALUES (?,?,?,?,?)
    """, (pid,q.source_question,q.wording,None if typed else q.correct_choice,int(q.shuffle_safe))).lastrowid
    if typed:
        db.execute("INSERT INTO typed_question_content VALUES (?,?,?,?)",
                   (qid,q.answer_kind,json.dumps(q.choices,ensure_ascii=False),
                    json.dumps(sorted(q.correct_ids),ensure_ascii=False)))
    else:
        db.executemany("INSERT INTO choice VALUES (?,?,?)",
                       [(qid, letter, text) for letter,text in q.choices])
    db.execute("INSERT INTO source_question_revision VALUES (?,?,?,?)", (qid,*key))
    db.execute("INSERT INTO question_provenance VALUES (?,?,?)",
               (qid,fingerprint,q.source_reference))
    return qid


def _assign(db, source_id, assignment):
    if not isinstance(assignment, Assignment):
        raise ValueError("Expected qualification assignment")
    if assignment.authority not in ("local","provider"):
        raise ValueError("Invalid membership authority")
    if not db.execute("SELECT 1 FROM qualification WHERE program_code=? AND code=?",
                      (assignment.program_code,assignment.qualification_code)).fetchone():
        raise ValueError("Unknown qualification")
    src = db.execute("SELECT divisible FROM content_source WHERE id=?", (source_id,)).fetchone()
    if src is None:
        raise ValueError("Unknown source")
    selected = assignment.questions
    mode = "whole" if selected is None else "subset"
    if selected is not None:
        if not src[0]:
            raise ValueError("Source is indivisible")
        if not isinstance(selected,tuple) or len(set(selected)) != len(selected):
            raise ValueError("Invalid subset identities")
        known = {r[0] for r in db.execute(
            "SELECT source_question FROM source_question WHERE source_id=?", (source_id,))}
        if not set(selected) <= known:
            raise ValueError("Unknown source question")
    key = (assignment.program_code,assignment.qualification_code,source_id)
    row = db.execute("""
        SELECT id,mode,authority FROM qualification_source
        WHERE program_code=? AND qualification_code=? AND source_id=?
    """, key).fetchone()
    if row is not None:
        current = {r[0] for r in db.execute(
            "SELECT source_question FROM qualification_source_question WHERE assignment_id=?", (row[0],))}
        if tuple(row)[1:] != (mode,assignment.authority) or (selected is not None and current != set(selected)):
            raise ValueError("Conflicting existing qualification assignment")
        return row[0]
    aid = db.execute("""
        INSERT INTO qualification_source(program_code,qualification_code,source_id,mode,authority)
        VALUES (?,?,?,?,?)
    """, (*key,mode,assignment.authority)).lastrowid
    if selected is not None:
        db.executemany("INSERT INTO qualification_source_question VALUES (?,?,?)",
                       [(aid,source_id,k) for k in selected])
    return aid


def assign_source(path, source_id, assignment):
    """Assign a whole source or a permitted subset independently of acquisition."""
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        return _assign(db, source_id, assignment)


def pending_new_questions(path):
    """Return each unresolved subset decision, separately per qualification."""
    with closing(connect(path)) as db:
        return [dict(r) for r in db.execute("""
            SELECT n.*,a.program_code,a.qualification_code
            FROM new_question_review n JOIN qualification_source a ON a.id=n.assignment_id
            WHERE n.decision='pending' ORDER BY n.assignment_id,n.source_question
        """)]


def decide_new_question(path, assignment_id, source_question, *, include):
    if type(include) is not bool:
        raise ValueError("Expected explicit include or leave-out decision")
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""
            SELECT source_id,decision FROM new_question_review
            WHERE assignment_id=? AND source_question=?
        """, (assignment_id,source_question)).fetchone()
        if row is None or row["decision"] != "pending":
            raise ValueError("No pending new-question decision")
        if include:
            db.execute("INSERT INTO qualification_source_question VALUES (?,?,?)",
                       (assignment_id,row["source_id"],source_question))
        db.execute("""
            UPDATE new_question_review SET decision=?
            WHERE assignment_id=? AND source_question=?
        """, ("include" if include else "leave-out",assignment_id,source_question))


def _reconcile_instructions(db, previous, pid, current):
    # Exact unchanged identity retains its link. Changed identities require an
    # explicit review; unresolved reviews survive another source publication.
    links = db.execute("""
        SELECT a.revision_id,m.question_id,r.source_question
        FROM source_revision_member m JOIN instructional_question a ON a.question_id=m.question_id
        JOIN source_question_revision r ON r.question_id=m.question_id
        WHERE m.pool_id=?
        UNION
        SELECT c.revision_id,c.old_question_id,r.source_question
        FROM instructional_reconciliation c
        JOIN source_question_revision r ON r.question_id=c.old_question_id
        LEFT JOIN instructional_association_review v
          ON v.revision_id=c.revision_id AND v.old_question_id=c.old_question_id AND v.pool_id=c.pool_id
        WHERE c.pool_id=? AND c.status IN ('changed','ambiguous','missing') AND v.id IS NULL
    """, (previous,previous)).fetchall()
    for revision,old,key in links:
        target,status = current.get(key,(None,"retired"))
        if status in ("retired","archived"):
            db.execute("INSERT INTO instructional_reconciliation VALUES (?,?,?,'withdrawn',NULL)",
                       (revision,old,pid))
        elif target != old:
            db.execute("INSERT INTO instructional_reconciliation VALUES (?,?,?,'changed',?)",
                       (revision,old,pid,target))


def install_revision(path, source, source_bytes, *, assignments=()):
    """Atomically acquire an independent source publication; return its pool ID.

    Stable source identities are adapter assertions, not wording matches.
    A missing prior eligible identity is a reconciliation blocker unless the
    adapter supplies explicit lifecycle information. No evidence is rewritten.
    Optional assignments are part of the same transaction, not source identity.
    """
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        return _install_revision(db, source, source_bytes, assignments=assignments)


def _install_revision(db, source, source_bytes, *, assignments=()):
    """Shared transaction-bound implementation for install and staged review."""
    _validate(source,source_bytes)
    checksum = sha256(source_bytes).hexdigest()
    synthetic = int(source.source_kind == "synthetic")
    row = db.execute("""
        SELECT id,kind,divisible FROM content_source WHERE namespace=? AND synthetic=?
    """, (source.source_namespace,synthetic)).fetchone()
    if row is None:
        source_id = db.execute("INSERT INTO content_source(namespace,kind,divisible) VALUES (?,?,?)",
                               (source.source_namespace,source.source_kind,int(source.divisible))).lastrowid
    else:
        source_id = row["id"]
        if (row["kind"],row["divisible"]) != (source.source_kind,int(source.divisible)):
            raise ValueError("Conflicting source kind or divisibility")
    existing = db.execute("""
        SELECT p.id,p.effective_from,p.effective_to,g.source_checksum,g.manifest_checksum
        FROM pool p JOIN generalized_pool_provenance g ON g.pool_id=p.id
        WHERE p.source_id=? AND p.revision=?
    """, (source_id,source.revision)).fetchone()
    source = replace(source,effective_from=source.effective_from or (
        existing["effective_from"] if existing else date.today().isoformat()),
        effective_to=source.effective_to or "9999-12-31")
    if source.effective_from > source.effective_to:
        raise ValueError("Invalid effective date range")
    manifest = _manifest(source)
    if existing is not None:
        if (existing["source_checksum"],existing["manifest_checksum"]) != (checksum,manifest):
            raise ValueError("Conflicting installed source revision")
        for assignment in assignments:
            _assign(db,source_id,assignment)
        return existing["id"]
    previous = db.execute("""
        SELECT id,effective_from FROM pool WHERE source_id=?
        ORDER BY effective_from DESC,id DESC LIMIT 1
    """, (source_id,)).fetchone()
    known = {r[0] for r in db.execute(
        "SELECT source_question FROM source_question WHERE source_id=?", (source_id,))}
    if previous:
        if source.effective_from < previous["effective_from"]:
            raise ValueError("Install source revisions in chronological order")
        prior = {r[0] for r in db.execute("""
            SELECT r.source_question FROM source_revision_member m
            JOIN source_question_revision r ON r.question_id=m.question_id
            WHERE m.pool_id=? AND m.status IN ('active','deprecated')
        """, (previous["id"],))}
        missing = prior - {q.source_question for q in source.questions}
        if missing:
            raise ValueError("Source reconciliation required for unexplained missing identities: "
                             + ", ".join(limits.diagnostic(v) for v in sorted(missing)[:8])
                             + (f" (and {len(missing)-8} more)" if len(missing)>8 else ""))
    pid = db.execute("""
        INSERT INTO pool(program_code,source_id,revision,effective_from,effective_to,source,synthetic)
        VALUES (NULL,?,?,?,?,?,?)
    """, (source_id,source.revision,source.effective_from,source.effective_to,source.source,synthetic)).lastrowid
    db.execute("""
        INSERT INTO generalized_pool_provenance
            (pool_id,source_namespace,source_kind,source_checksum,manifest_checksum)
        VALUES (?,?,?,?,?)
    """, (pid,source.source_namespace,source.source_kind,checksum,manifest))
    current = {}
    for q in source.questions:
        qid = _question_id(db,source_id,q,pid)
        db.execute("INSERT INTO source_revision_member VALUES (?,?,?,?,?)",
                   (pid,source_id,qid,q.status,q.source_reference))
        current[q.source_question] = (qid,q.status)
        if q.source_question not in known and q.status in ("active","deprecated"):
            db.execute("""
                INSERT INTO new_question_review(assignment_id,source_id,source_question,introduced_pool_id)
                SELECT id,source_id,?,? FROM qualification_source WHERE source_id=? AND mode='subset'
            """, (q.source_question,pid,source_id))
    if previous:
        _reconcile_instructions(db,previous["id"],pid,current)
    for assignment in assignments:
        _assign(db,source_id,assignment)
    return pid
