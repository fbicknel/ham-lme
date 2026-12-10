"""Source-neutral, transactional ingestion of normalized non-radio pool revisions.

Internal adapter contract, not a public exchange format. The caller is responsible
for lawful acquisition, source authenticity and explicit provider membership.
The current storage supports text-only four-choice single-answer records.
"""
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import date
from hashlib import sha256
import json

from .database import connect


@dataclass(frozen=True)
class QuestionRecord:
    source_question: str
    source_revision: str
    wording: str
    choices: tuple[tuple[str, str], ...]
    correct_choice: str
    source_reference: str
    shuffle_safe: bool = False


@dataclass(frozen=True)
class PoolRevision:
    program_code: str
    qualification_code: str
    revision: str
    effective_from: str
    effective_to: str
    source_namespace: str
    source_kind: str
    source: str
    questions: tuple[QuestionRecord, ...]


def _text(value, name, *, identifier=False):
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        raise ValueError(f"Invalid {name}")
    if identifier and value != value.strip():
        raise ValueError(f"Invalid {name}")


def _digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":")).encode("utf-8")).hexdigest()


def _content(q):
    return (q.wording, q.choices, q.correct_choice, q.shuffle_safe)


def _validate(pool, source_bytes):
    if not isinstance(pool, PoolRevision):
        raise ValueError("Expected a normalized pool revision")
    for field in ("program_code", "qualification_code", "revision", "source_namespace"):
        _text(getattr(pool, field), field, identifier=True)
    _text(pool.source, "source")
    if pool.program_code == "amateur-radio":
        raise ValueError("Use the NCVEC adapter for amateur radio")
    if pool.source_kind not in ("official", "practice", "synthetic"):
        raise ValueError("Invalid source kind")
    for value in (pool.effective_from, pool.effective_to):
        if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
            raise ValueError("Expected ISO effective dates")
    if pool.effective_from > pool.effective_to:
        raise ValueError("Invalid effective date range")
    if not isinstance(source_bytes, bytes) or not source_bytes:
        raise ValueError("Source bytes are required")
    if not isinstance(pool.questions, tuple) or not pool.questions:
        raise ValueError("Empty or invalid question population")
    seen = set()
    for q in pool.questions:
        if not isinstance(q, QuestionRecord):
            raise ValueError("Unsupported question record")
        for field in ("source_question", "source_revision"):
            _text(getattr(q, field), field, identifier=True)
        _text(q.wording, "wording")
        _text(q.source_reference, "source reference")
        if q.source_question in seen:
            raise ValueError("Duplicate source question in pool")
        seen.add(q.source_question)
        if (not isinstance(q.choices, tuple) or len(q.choices) != 4
                or any(not isinstance(c, tuple) or len(c) != 2 for c in q.choices)
                or tuple(c[0] for c in q.choices) != tuple("ABCD")):
            raise ValueError("Current storage requires four labeled choices")
        for _, wording in q.choices:
            _text(wording, "choice wording")
        if q.correct_choice not in tuple("ABCD") or type(q.shuffle_safe) is not bool:
            raise ValueError("Invalid correct choice or shuffle policy")


def _manifest(pool):
    # Question order in the source is not part of pool membership identity.
    data = asdict(pool)
    data["questions"] = sorted(data["questions"], key=lambda q: q["source_question"])
    return _digest(data)


def _question_id(db, pool, q, pid, synthetic):
    key = (pool.program_code, synthetic, pool.source_namespace,
           q.source_question, q.source_revision)
    existing = db.execute("""
        SELECT q.id,q.wording,q.correct_choice,q.shuffle_safe,q.withdrawn,q.figure,
               v.checksum,g.source_kind
        FROM question_source_identity s JOIN question q ON q.id=s.question_id
        LEFT JOIN question_provenance v ON v.question_id=q.id
        LEFT JOIN generalized_pool_provenance g ON g.pool_id=q.pool_id
        WHERE s.program_code=? AND s.synthetic=? AND s.source_namespace=?
          AND s.source_question=? AND s.source_revision=?
    """, key).fetchone()
    fingerprint = _digest(_content(q))
    if existing is not None:
        choices = tuple(tuple(row) for row in db.execute(
            "SELECT letter,wording FROM choice WHERE question_id=? ORDER BY letter",
            (existing["id"],)))
        content = (existing["wording"], choices, existing["correct_choice"],
                   bool(existing["shuffle_safe"]))
        if (existing["withdrawn"] or existing["figure"] is not None
                or existing["source_kind"] != pool.source_kind
                or content != _content(q) or existing["checksum"] != fingerprint):
            raise ValueError("Conflicting source question revision: " + q.source_question)
        db.execute("INSERT INTO shared_pool_question VALUES (?,?,?)",
                   (pid, existing["id"], q.source_reference))
        return existing["id"]
    qid = db.execute("""
        INSERT INTO question(pool_id,official_id,wording,correct_choice,shuffle_safe)
        VALUES (?,?,?,?,?)
    """, (pid, q.source_question, q.wording, q.correct_choice,
          int(q.shuffle_safe))).lastrowid
    db.executemany("INSERT INTO choice VALUES (?,?,?)",
                   [(qid, letter, text) for letter, text in q.choices])
    db.execute("INSERT INTO question_source_identity VALUES (?,?,?,?,?,?)", (qid, *key))
    db.execute("INSERT INTO question_provenance VALUES (?,?,?)",
               (qid, fingerprint, q.source_reference))
    return qid


def install_revision(path, pool, source_bytes):
    """Install an entire normalized pool atomically; return its persistent ID.

    Reimports of identical bytes and normalized metadata are idempotent.
    A source question revision can be reused only with identical content and
    explicit inclusion in the destination pool. A new revision is a new ID.
    """
    _validate(pool, source_bytes)
    source_checksum = sha256(source_bytes).hexdigest()
    manifest_checksum = _manifest(pool)
    synthetic = int(pool.source_kind == "synthetic")
    scope = (pool.program_code, pool.qualification_code, synthetic)
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM qualification WHERE program_code=? AND code=?",
                          scope[:2]).fetchone():
            raise ValueError("Unknown program or qualification; install catalog first")
        existing = db.execute("""
            SELECT p.id,g.source_namespace,g.source_kind,g.source_checksum,g.manifest_checksum
            FROM pool p LEFT JOIN generalized_pool_provenance g ON g.pool_id=p.id
            WHERE p.program_code=? AND p.qualification_code=? AND p.synthetic=? AND p.revision=?
        """, (*scope,pool.revision)).fetchone()
        if existing is not None:
            if tuple(existing)[1:] != (pool.source_namespace,pool.source_kind,
                                       source_checksum,manifest_checksum):
                raise ValueError("Conflicting installed pool revision")
            return existing["id"]
        previous = db.execute("""
            SELECT p.id,p.effective_from,g.source_namespace,g.source_kind
            FROM pool p LEFT JOIN generalized_pool_provenance g ON g.pool_id=p.id
            WHERE p.program_code=? AND p.qualification_code=? AND p.synthetic=?
            ORDER BY p.effective_from DESC,p.id DESC
        """, scope).fetchall()
        # A single active lineage per qualification/population is all that
        # schema 23 can represent without conflating official and practice pools.
        if any((r["source_namespace"],r["source_kind"]) !=
               (pool.source_namespace,pool.source_kind) for r in previous):
            raise ValueError("Conflicting provider or source kind in qualification")
        if previous and pool.effective_from < previous[0]["effective_from"]:
            raise ValueError("Install generalized revisions in chronological order")
        pid = db.execute("""
            INSERT INTO pool(program_code,generic_qualification,revision,
                             effective_from,effective_to,source,synthetic)
            VALUES (?,?,?,?,?,?,?)
        """, (pool.program_code,pool.qualification_code,pool.revision,
              pool.effective_from,pool.effective_to,pool.source,synthetic)).lastrowid
        db.execute("""
            INSERT INTO generalized_pool_provenance
                (pool_id,source_namespace,source_kind,source_checksum,manifest_checksum)
            VALUES (?,?,?,?,?)
        """, (pid,pool.source_namespace,pool.source_kind,source_checksum,manifest_checksum))
        members = {_question_id(db,pool,q,pid,synthetic) for q in pool.questions}
        if previous:
            # Never silently lose instructional continuity. The legacy NCVEC
            # reconciliation is class/owner-specific; generalized reconciliation
            # must be implemented before replacing linked identities.
            linked = {r[0] for r in db.execute("""
                SELECT DISTINCT m.question_id FROM pool_question_membership m
                JOIN instructional_question a ON a.question_id=m.question_id
                WHERE m.pool_id=?
            """, (previous[0]["id"],))}
            if linked - members:
                raise ValueError("Generalized instructional reconciliation required")
        return pid
