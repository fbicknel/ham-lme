"""Persistent program scope and qualification-selection policy.

One learner database owns its active program; program policy is independent
of source ownership and learner history. Existing radio and generalized Learning share this configuration.
"""
from contextlib import closing
from dataclasses import dataclass

from . import catalog
from .database import connect


RADIO = "amateur-radio"


@dataclass(frozen=True)
class ProgramScope:
    program_code: str
    multi_qualification: bool


def _identifier(value):
    return (isinstance(value, str) and bool(value.strip())
            and value == value.strip() and "\x00" not in value)


def _label(value):
    return isinstance(value, str) and bool(value.strip()) and "\x00" not in value


def _policy(db, program_code):
    row = db.execute("""
        SELECT multi_qualification FROM program_scope_policy WHERE program_code=?
    """, (program_code,)).fetchone()
    if row is None:
        raise ValueError("Unknown program or missing scope policy")
    return ProgramScope(program_code, bool(row[0]))


def active_scope(db):
    """Read current preference on the caller's connection."""
    row = db.execute("SELECT program_code FROM active_program_preference WHERE singleton=1").fetchone()
    if row is None:
        raise ValueError("Missing active program preference")
    return _policy(db, row[0])


def program_scope(db, program_code):
    return _policy(db, program_code)


def select_program(path, program_code):
    """Persist the active program, without modifying qualification membership."""
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        scope = _policy(db, program_code)
        db.execute("""
            INSERT INTO active_program_preference VALUES (1,?)
            ON CONFLICT(singleton) DO UPDATE SET program_code=excluded.program_code
        """, (program_code,))
        return scope


def set_multi_qualification(path, program_code, enabled):
    """Change selection capability, never the underlying qualification content."""
    if type(enabled) is not bool:
        raise ValueError("Expected boolean multi-qualification policy")
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        _policy(db, program_code)
        db.execute("UPDATE program_scope_policy SET multi_qualification=? WHERE program_code=?",
                   (int(enabled), program_code))
        return _policy(db, program_code)


def create_program(path, program_code, label, qualifications=(), *, multi_qualification=False):
    """Atomically create catalog identities and initial scope capability.

    Qualifications are (stable code, display label) pairs in display order.
    Empty programs are allowed; no examination is eligible until a
    qualification is created and assigned content.
    """
    if not _identifier(program_code) or not _label(label):
        raise ValueError("Invalid program code or label")
    if type(multi_qualification) is not bool:
        raise ValueError("Expected boolean multi-qualification policy")
    qualifications = tuple(qualifications)
    if any(not isinstance(q, (tuple, list)) or len(q) != 2
           or not _identifier(q[0]) or not _label(q[1]) for q in qualifications):
        raise ValueError("Invalid qualification code or label")
    if len({q[0] for q in qualifications}) != len(qualifications):
        raise ValueError("Duplicate qualification code")
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM program WHERE code=?", (program_code,)).fetchone():
            raise ValueError("Program already exists")
        db.execute("INSERT INTO program VALUES (?,?)", (program_code,label))
        db.executemany("INSERT INTO qualification VALUES (?,?,?,?)",
                       [(program_code, code, title, n)
                        for n, (code, title) in enumerate(qualifications)])
        db.execute("UPDATE program_scope_policy SET multi_qualification=? WHERE program_code=?",
                   (int(multi_qualification), program_code))
        return _policy(db, program_code)


def validate_selection(db, qualification_codes, *, program_code=None):
    """Validate an explicit new-learning scope against the chosen program.

    Return stable program and qualification codes in caller order. Historical
    review/resume must use saved scope instead of applying this current policy.
    """
    scope = active_scope(db) if program_code is None else _policy(db, program_code)
    if isinstance(qualification_codes, str):
        raise ValueError("Pass qualification codes as a sequence")
    codes = tuple(qualification_codes)
    if not codes or any(not _identifier(c) for c in codes):
        raise ValueError("Select at least one valid qualification")
    if len(set(codes)) != len(codes):
        raise ValueError("Duplicate qualification selection")
    known = {q.code for q in catalog.qualifications(db, scope.program_code)}
    if not set(codes) <= known:
        raise ValueError("Unknown qualification in program")
    if len(codes) > 1 and not scope.multi_qualification:
        raise ValueError("Program permits only one qualification per examination")
    return scope.program_code, codes


def add_qualification(path, program_code, code, label):
    """Append a stable qualification identity; do not implicitly assign a source."""
    if not _identifier(code) or not _label(label):
        raise ValueError("Invalid qualification code or label")
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        _policy(db,program_code)
        if db.execute("SELECT 1 FROM qualification WHERE program_code=? AND code=?",
                      (program_code,code)).fetchone():
            raise ValueError("Qualification already exists")
        ordinal = db.execute("SELECT coalesce(max(ordinal)+1,0) FROM qualification WHERE program_code=?",
                             (program_code,)).fetchone()[0]
        db.execute("INSERT INTO qualification VALUES (?,?,?,?)",(program_code,code,label,ordinal))
        return catalog.Qualification(program_code,code,label,ordinal)


def rename_program(path,program_code,label):
    """Change only a display label; program and historical identities are unchanged."""
    if not _label(label):
        raise ValueError("Invalid program label")
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        _policy(db,program_code)
        db.execute("UPDATE program SET label=? WHERE code=?",(label,program_code))


def rename_qualification(path,program_code,code,label):
    if not _label(label):
        raise ValueError("Invalid qualification label")
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        result = db.execute("UPDATE qualification SET label=? WHERE program_code=? AND code=?",
                            (label,program_code,code))
        if result.rowcount!=1:
            raise ValueError("Unknown qualification")
