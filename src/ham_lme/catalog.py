"""Program, qualification and subject identities, independent of examination format.

The schema-22 legacy pool projection is intentionally read-only. Generic
pool storage and question-to-subject associations arrive in later slices.
Callers own the connection and transaction.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Program:
    code: str
    label: str


@dataclass(frozen=True)
class Qualification:
    program_code: str
    code: str
    label: str
    ordinal: int


@dataclass(frozen=True)
class Subject:
    program_code: str
    code: str
    label: str
    parent_code: str | None
    ordinal: int


@dataclass(frozen=True)
class PoolScope:
    program_code: str
    qualification_code: str


def programs(db):
    return [Program(*row) for row in db.execute(
        "SELECT code,label FROM program ORDER BY code")]


def qualifications(db, program_code):
    return [Qualification(*row) for row in db.execute(
        """SELECT program_code,code,label,ordinal FROM qualification
           WHERE program_code=? ORDER BY ordinal,code""", (program_code,))]


def subjects(db, program_code, parent_code=None):
    """Return immediate children; None selects roots, without a depth limit."""
    return [Subject(*row) for row in db.execute(
        """SELECT program_code,code,label,parent_code,ordinal FROM subject
           WHERE program_code=? AND parent_code IS ? ORDER BY ordinal,code""",
        (program_code,parent_code))]


def pool_scope(db, pool_id):
    row = db.execute(
        """SELECT program_code,qualification_code FROM legacy_pool_scope
           WHERE pool_id=?""", (pool_id,)).fetchone()
    if row is None:
        raise ValueError("Unknown pool")
    return PoolScope(*row)
