"""Immutable scoped examination identity and historical compatibility."""
import json
from contextlib import closing

from .database import connect


def _available(db):
    # Historical migration tests and old schema callers retain compatibility.
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='exam_scope'").fetchone() is not None


def _stored(db, sid):
    if not _available(db):
        return None
    row = db.execute("SELECT snapshot FROM exam_scope WHERE session_id=?", (sid,)).fetchone()
    return json.loads(row[0]) if row else None


def _save(db, sid, telemetry):
    snapshot = {k: telemetry[k] for k in (
        "program", "qualifications", "memberships", "as_of", "synthetic")}
    snapshot["origin"] = "explicit"
    if "practice_profile" in telemetry:
        snapshot["practice_profile"]=telemetry["practice_profile"]
    db.execute("INSERT INTO exam_scope VALUES (?,?,?)",
               (sid, snapshot["program"], json.dumps(snapshot, sort_keys=True)))


def _inherit(db, source, target):
    if _available(db):
        db.execute("""INSERT INTO exam_scope(session_id,program_code,snapshot)
            SELECT ?,program_code,snapshot FROM exam_scope WHERE session_id=?""",
                   (target, source))


def _historical(db, sid):
    """Infer only demonstrated radio ownership, never today's eligibility.

    Older sessions did not persist explicit qualification membership. Return
    observed radio question classes and population, or unknown for ambiguous
    non-radio records. Do not persist inferred data as explicit scope.
    """
    rows = db.execute("""
        SELECT DISTINCT q.id,p.license_class,p.synthetic,p.program_code
        FROM question q JOIN pool p ON p.id=q.pool_id
        WHERE q.id IN (
            SELECT question_id FROM adaptive_candidate WHERE session_id=?
            UNION SELECT question_id FROM exam_question WHERE session_id=?
        ) ORDER BY q.id
    """, (sid,sid)).fetchall()
    if not rows or any(r[3] != "amateur-radio" or r[1] not in ("T","G","E") for r in rows):
        return None
    populations = {c:[r[0] for r in rows if r[1]==c] for c in "TGE"}
    populations = {k:v for k,v in populations.items() if v}
    populations_seen = {r[2] for r in rows}
    return {"program":"amateur-radio", "qualifications":list(populations),
            "memberships":populations, "as_of":None,
            "synthetic":bool(next(iter(populations_seen))) if len(populations_seen)==1 else None,
            "origin":"observed-legacy"}


def examination_scope(path, sid):
    """Explicit scope snapshot or best available historical radio attribution."""
    with closing(connect(path)) as db:
        db.execute("BEGIN")
        if not db.execute("SELECT 1 FROM exam_session WHERE id=?", (sid,)).fetchone():
            raise ValueError("Unknown session")
        return _stored(db,sid) or _historical(db,sid)


def session_ids_for_program(path, program_code, *, include_archived=False):
    """Filter retained sessions without changing them; unknowns remain global."""
    with closing(connect(path)) as db:
        db.execute("BEGIN")
        if not db.execute("SELECT 1 FROM program WHERE code=?", (program_code,)).fetchone():
            raise ValueError("Unknown program")
        result = []
        for sid, in db.execute("""SELECT id FROM exam_session
            WHERE (? OR archived_at IS NULL) ORDER BY id DESC""", (include_archived,)):
            scope = _stored(db,sid) or _historical(db,sid)
            if scope is not None and scope["program"] == program_code:
                result.append(sid)
        return result
