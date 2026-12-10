"""Program, qualification and subject identities, independent of examination format.

Pool ownership and qualification membership are distinct. Question IDs
remain the canonical identity for selection and learner evidence.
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
        """SELECT program_code,qualification_code FROM pool
           WHERE id=?""", (pool_id,)).fetchone()
    if row is None:
        raise ValueError("Unknown pool")
    if row[0] is None:
        raise ValueError("Source-owned pool has no single qualification scope")
    return PoolScope(*row)


def eligible_memberships(db, program_code, qualification_codes, *, as_of, synthetic=False):
    """Map qualifications to current question IDs, without duplicating identity.

    Latest effective revision wins per qualification. Membership in a current
    pool establishes eligibility even if the owning pool has since expired.
    Callers supply an ISO date and own the read transaction.
    """
    from datetime import date
    codes = tuple(dict.fromkeys(qualification_codes))
    if not codes:
        raise ValueError("Select at least one qualification")
    known = {q.code for q in qualifications(db, program_code)}
    if not set(codes) <= known:
        raise ValueError("Unknown qualification in program")
    day = date.fromisoformat(as_of).isoformat()
    result = {code: [] for code in codes}
    for code, qid in db.execute("""
        WITH eligible AS (
            SELECT id,qualification_code,row_number() OVER (
                PARTITION BY qualification_code ORDER BY effective_from DESC,id DESC
            ) AS rank
            FROM pool WHERE program_code=? AND synthetic=?
                AND effective_from<=? AND effective_to>=?
        )
        SELECT DISTINCT p.qualification_code,q.id
        FROM eligible p JOIN pool_question_membership m ON m.pool_id=p.id
        JOIN question q ON q.id=m.question_id
        WHERE p.rank=1 AND q.withdrawn=0
        ORDER BY p.qualification_code,q.id
    """, (program_code,int(synthetic),day,day)):
        if code in result:
            result[code].append(qid)
    # Source-owned revisions use explicit assignments, independent of program.
    # Radio sources project the existing NCVEC effective-pool behavior.
    for code, qid in db.execute("""
        WITH current_source AS (
            SELECT p.*, row_number() OVER (
                PARTITION BY source_id ORDER BY effective_from DESC,id DESC
            ) AS rank
            FROM pool p WHERE source_id IS NOT NULL AND effective_from<=?
        ), current_radio AS (
            SELECT p.*, row_number() OVER (
                PARTITION BY license_class,synthetic ORDER BY effective_from DESC,id DESC
            ) AS rank
            FROM pool p WHERE program_code='amateur-radio' AND effective_from<=?
              AND effective_to>=?
        )
        SELECT a.qualification_code,m.question_id
        FROM qualification_source a JOIN content_source s ON s.id=a.source_id
        JOIN current_source p ON p.source_id=s.id
        JOIN source_revision_member m ON m.pool_id=p.id
        JOIN source_question_revision r ON r.question_id=m.question_id
        JOIN question q ON q.id=m.question_id
        WHERE a.program_code=? AND s.synthetic=? AND p.rank=1 AND p.effective_to>=?
          AND q.withdrawn=0 AND m.status IN ('active','deprecated')
          AND (a.mode='whole' OR EXISTS (
              SELECT 1 FROM qualification_source_question x
              WHERE x.assignment_id=a.id AND x.source_question=r.source_question))
        UNION
        SELECT a.qualification_code,q.id
        FROM qualification_source a JOIN content_source s ON s.id=a.source_id
        JOIN current_radio p ON p.license_class=s.radio_class AND p.synthetic=s.synthetic
        JOIN question q ON q.pool_id=p.id
        WHERE a.program_code=? AND s.synthetic=? AND p.rank=1 AND q.withdrawn=0
        ORDER BY 1,2
    """, (day,day,day,program_code,int(synthetic),day,program_code,int(synthetic))):
        if code in result:
            result[code].append(qid)
    return {code: tuple(sorted(set(ids))) for code, ids in result.items()}


def eligible_question_ids(db, program_code, qualification_codes, *, as_of, synthetic=False):
    """Distinct union population, without weighting by membership count."""
    memberships = eligible_memberships(db, program_code, qualification_codes,
                                       as_of=as_of, synthetic=synthetic)
    return tuple(sorted({qid for ids in memberships.values() for qid in ids}))
