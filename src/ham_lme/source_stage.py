"""Persistent, private staged source candidates; not an exchange format.

Preview uses the actual installer in a rolled-back transaction. Commit repeats
validation under the same write lock as the baseline check.
"""
import base64
from contextlib import closing
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path

from . import candidate_io as files
from .database import connect
from .source_limits import read_document, MAX_SOURCE_BYTES
from .pool_ingest import Assignment, ChoiceQuestionRecord, QuestionRecord, SourceRevision, _install_revision

# Deliberately excludes learner attempts, mastery and examination history.
# Changes to catalog, source data or instructional reconciliation require a
# fresh review, including unrelated source changes (conservative by design).
_TABLES = (
    "program", "qualification", "content_source", "pool", "question", "choice", "typed_question_content",
    "question_provenance", "generalized_pool_provenance", "source_question",
    "source_question_revision", "source_revision_member", "qualification_source",
    "qualification_source_question", "new_question_review",
    "instructional_question", "instructional_reconciliation",
    "instructional_association_review",
)


def _encoded(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":")).encode("utf-8")


def _baseline(db):
    digest = sha256()
    for table in _TABLES:
        digest.update(_encoded(table))
        for row in db.execute(f'SELECT * FROM "{table}" ORDER BY rowid'):
            digest.update(_encoded([{"bytes": x.hex()} if isinstance(x, bytes)
                                    else x for x in row]))
    return digest.hexdigest()


def _membership(db, pid):
    if pid is None:
        return {}
    return {r[0]: (r[1], r[2], r[3]) for r in db.execute("""
        SELECT q.source_question,q.source_revision,m.status,m.source_reference
        FROM source_revision_member m JOIN source_question_revision q
          ON q.question_id=m.question_id WHERE m.pool_id=?
    """, (pid,))}


def _preview(db, source, raw, assignments):
    row = db.execute("""
        SELECT p.id FROM pool p JOIN content_source s ON s.id=p.source_id
        WHERE s.namespace=? AND s.synthetic=?
        ORDER BY p.effective_from DESC,p.id DESC LIMIT 1
    """, (source.source_namespace, int(source.source_kind == "synthetic"))).fetchone()
    previous = _membership(db, row[0] if row else None)
    pid = _install_revision(db, source, raw, assignments=assignments)
    current = _membership(db, pid)
    pool = db.execute("SELECT source_id,effective_from,effective_to FROM pool WHERE id=?",
                      (pid,)).fetchone()
    common = previous.keys() & current.keys()
    return {
        "namespace": source.source_namespace, "revision": source.revision,
        "source": source.source, "kind": source.source_kind,
        "divisible": source.divisible,
        "effective_from": pool["effective_from"], "effective_to": pool["effective_to"],
        "checksum": sha256(raw).hexdigest(),
        "added": sorted(current.keys() - previous.keys()),
        "missing": sorted(previous.keys() - current.keys()),
        "changed": sorted(k for k in common if previous[k][0] != current[k][0]),
        "status_changed": sorted(k for k in common if previous[k][1] != current[k][1]),
        "reference_changed": sorted(k for k in common if previous[k][2] != current[k][2]),
        "unchanged": sorted(k for k in common if previous[k] == current[k]),
        "population": {status: sum(v[1] == status for v in current.values())
                       for status in ("active", "deprecated", "retired", "archived")},
        "assignments": json.loads(_encoded([asdict(a) for a in assignments])),
        "pending_subset_reviews": [list(r) for r in db.execute("""
            SELECT a.program_code,a.qualification_code,n.source_question
            FROM new_question_review n JOIN qualification_source a ON a.id=n.assignment_id
            WHERE n.source_id=? AND n.decision='pending'
            ORDER BY a.program_code,a.qualification_code,n.source_question
        """, (pool["source_id"],))],
        "instruction_reviews": [list(r) for r in db.execute("""
            SELECT revision_id,old_question_id,status
            FROM instructional_reconciliation WHERE pool_id=?
            ORDER BY revision_id,old_question_id
        """, (pid,))],
    }, pid


def _candidate_path(path, candidate):
    return files.checked_path(candidate,path)


def stage(path, candidate, source, source_bytes, *, assignments=()):
    """Validate and save a private candidate without modifying installed rows."""
    candidate = _candidate_path(path, candidate)
    # Do not silently overwrite an unrelated existing file.
    if candidate.exists():
        raise FileExistsError("Candidate exists; review or discard it first")
    assignments = tuple(assignments)
    with closing(connect(path)) as db:
        db.execute("BEGIN IMMEDIATE")
        try:
            baseline = _baseline(db)
            report, _ = _preview(db, source, source_bytes, assignments)
        finally:
            db.rollback()
    payload = dict(version=1, baseline=baseline, source=asdict(source),
                   raw=base64.b64encode(source_bytes).decode("ascii"),
                   assignments=[asdict(a) for a in assignments], report=report)
    envelope = dict(payload=payload, checksum=sha256(_encoded(payload)).hexdigest())
    files.publish(candidate, _encoded(envelope))
    return report


def stage_local(path, candidate, document, adapter, *, assignments=()):
    """An internal adapter receives original bytes and resolved file URI.

    It must return a normalized SourceRevision; it decides source identity,
    reference and kind. A filename is not a source identity.
    """
    raw,location=read_document(document,forbidden=(path,candidate))
    source = adapter(raw,location)
    return stage(path, candidate, source, raw, assignments=assignments)


def _load(data):
    try:
        envelope = json.loads(data.decode("utf-8"))
        payload = envelope["payload"]
        if envelope["checksum"] != sha256(_encoded(payload)).hexdigest():
            raise ValueError("Candidate checksum mismatch")
        if payload["version"] != 1:
            raise ValueError("Unsupported candidate version")
        data = dict(payload["source"])
        data["questions"] = tuple(
            ChoiceQuestionRecord(**{**q, "choices": tuple(tuple(c) for c in q["choices"]),
                                    "correct_ids": tuple(q["correct_ids"])})
            if "answer_kind" in q else
            QuestionRecord(**{**q, "choices": tuple(tuple(c) for c in q["choices"])})
            for q in data["questions"])
        source = SourceRevision(**data)
        raw = base64.b64decode(payload["raw"], validate=True)
        if not raw or len(raw)>MAX_SOURCE_BYTES:
            raise ValueError("Invalid candidate source size")
        assignments = tuple(Assignment(**{
            **a, "questions": None if a["questions"] is None else tuple(a["questions"])
        }) for a in payload["assignments"])
        return payload, source, raw, assignments
    except (KeyError, TypeError, AttributeError, RecursionError, UnicodeError) as exc:
        raise ValueError("Invalid candidate") from exc


def reviewed(candidate):
    snapshot=files.read(candidate)
    payload, _, _, _ = _load(snapshot.data)
    return payload["report"],snapshot.digest


def review(candidate):
    return reviewed(candidate)[0]


def commit(path, candidate, *, expected=None):
    candidate = _candidate_path(path, candidate)
    with files.locked(candidate):
        snapshot=files.read(candidate,expected=expected)
        payload, source, raw, assignments = _load(snapshot.data)
        with closing(connect(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if _baseline(db) != payload["baseline"]:
                raise ValueError("Installed baseline changed; stage again")
            report, pid = _preview(db, source, raw, assignments)
            if report != payload["report"]:
                raise ValueError("Candidate review changed; stage again")
            files.require_unchanged(snapshot)
        files.remove(snapshot,committed=True)
    return pid


def discard(candidate, *, expected=None):
    candidate=files.checked_path(candidate)
    if not candidate.exists() and expected is None:
        return
    with files.locked(candidate):
        snapshot=files.read(candidate,expected=expected)
        _load(snapshot.data)
        files.remove(snapshot)
