"""Immutable administrator Practice Exam definitions."""
from contextlib import closing
from dataclasses import asdict
from datetime import date
import json

from .catalog import eligible_memberships
from .database import connect
from .scoped_learning import _snapshot
from . import practice_profile

MAX_QUESTIONS = 10000
MAX_SNAPSHOT_BYTES = 16 * 1024 * 1024
MAX_SECONDS = 86400
OVERRIDABLE = ("shuffle_questions", "shuffle_answers", "time_limit_seconds")


def _identity(value):
    return (isinstance(value,str) and 0 < len(value) <= 160
            and value == value.strip() and value.isprintable())


def _sequence(value,limit,valid,label,*,empty=False):
    if not isinstance(value,(tuple,list)) or len(value)>limit:
        raise ValueError(f"Invalid {label}")
    result=tuple(value)
    if (not result and not empty) or any(not valid(v) for v in result):
        raise ValueError(f"Invalid {label}")
    if len(set(result))!=len(result):
        raise ValueError(f"Duplicate {label}")
    return result


def create_definition(path, program_code, qualification_codes, label, *,
                      count=None, fixed_ids=None, synthetic=False, as_of=None,
                      shuffle_questions=False, shuffle_answers=False,
                      time_limit_seconds=None, allow_overrides=(), source_quotas=None, profile_reference=None):
    """Create one immutable, locally authored definition.

    Explicit administrator scope is independent of the learner's mixing policy.
    Generated populations are count-based, not mastery-weighted. Fixed
    populations freeze exact question presentations and selected memberships.
    No practice attempt can be launched by this API.
    """
    if not _identity(program_code) or not _identity(label):
        raise ValueError("Invalid practice program or label")
    codes=_sequence(qualification_codes,1000,_identity,"qualification codes")
    if any(type(v) is not bool for v in (synthetic,shuffle_questions,shuffle_answers)):
        raise ValueError("Expected boolean practice options")
    if time_limit_seconds is not None and (type(time_limit_seconds) is not int
            or not 1<=time_limit_seconds<=MAX_SECONDS):
        raise ValueError("Time limit must be 1 to 86400 seconds, or absent")
    overrides=_sequence(allow_overrides,len(OVERRIDABLE),
                        lambda v: isinstance(v,str) and v in OVERRIDABLE,
                        "override settings",empty=True)
    profile=None
    if source_quotas is not None:
        if count is not None or fixed_ids is not None:
            raise ValueError("Profile quotas determine the locked count")
        profile=practice_profile.normalize(source_quotas,profile_reference)
        count=sum(n for _,n in profile["source_quotas"])
    elif profile_reference is not None:
        raise ValueError("Profile reference requires source quotas")
    if (count is None)==(fixed_ids is None):
        raise ValueError("Specify exactly one generated count or fixed population")
    if fixed_ids is not None:
        ids=_sequence(fixed_ids,MAX_QUESTIONS,
                      lambda v: type(v) is int and 0<v<=2**63-1,"fixed question IDs")
        count=len(ids)
    else:
        ids=()
        if type(count) is not int or not 1<=count<=MAX_QUESTIONS:
            raise ValueError("Practice question count must be 1 to 10000")
    day=date.today().isoformat() if as_of is None else date.fromisoformat(as_of).isoformat()
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        memberships=eligible_memberships(db,program_code,codes,as_of=day,synthetic=synthetic)
        population={qid for members in memberships.values() for qid in members}
        if count>len(population) or not set(ids)<=population:
            raise ValueError("Practice population exceeds or falls outside eligible scope")
        if profile is not None:
            practice_profile.resolve(db,program_code,codes,day,synthetic,profile)
        fixed=set(ids)
        snapshot={
            "version":1,"qualifications":list(codes),"as_of":day,"synthetic":synthetic,
            "authority":"local","shuffle_questions":shuffle_questions,
            "shuffle_answers":shuffle_answers,"time_limit_seconds":time_limit_seconds,
            "allow_overrides":list(overrides),
            "fixed_memberships":{code:[qid for qid in members if qid in fixed]
                                 for code,members in memberships.items()} if ids else None,
            "fixed_questions":[],"fixed_shuffle_safe":{},
        }
        if profile is not None:
            snapshot["authority"]="administrator-profile"
            snapshot["profile"]=profile
        # Limit aggregate serialized content while collecting fixed snapshots.
        # Avoid constructing an unbounded list of large question texts.
        size=0
        for qid in ids:
            question=asdict(_snapshot(db,qid,memberships,None,False))
            snapshot["fixed_shuffle_safe"][str(qid)]=bool(db.execute(
                "SELECT shuffle_safe FROM question WHERE id=?",(qid,)).fetchone()[0])
            size+=len(json.dumps(question,ensure_ascii=False).encode("utf-8"))
            if size>MAX_SNAPSHOT_BYTES:
                raise ValueError("Practice definition snapshot exceeds size limit")
            snapshot["fixed_questions"].append(question)
        encoded=json.dumps(snapshot,ensure_ascii=False,separators=(",",":"))
        if len(encoded.encode("utf-8"))>MAX_SNAPSHOT_BYTES:
            raise ValueError("Practice definition snapshot exceeds size limit")
        return db.execute("""INSERT INTO practice_definition
            (program_code,label,population_kind,question_count,snapshot) VALUES (?,?,?,?,?)""",
            (program_code,label,"fixed" if ids else "generated",count,encoded)).lastrowid


def _summary(row):
    result=dict(row)
    del result["snapshot"]
    return result


def list_definitions(path, *, program_code=None):
    """Administrative inventory, without disclosing answer keys."""
    with closing(connect(path)) as db:
        return [dict(r) for r in db.execute("""SELECT id,program_code,label,population_kind,
            question_count,created_at FROM practice_definition
            WHERE (? IS NULL OR program_code=?) ORDER BY id""",(program_code,program_code))]


def read_definition(path, definition_id):
    """Internal administrative read of retained definition (includes fixed keys)."""
    if type(definition_id) is not int or not 0<definition_id<=2**63-1:
        raise ValueError("Invalid practice definition ID")
    with closing(connect(path)) as db:
        row=db.execute("SELECT * FROM practice_definition WHERE id=?",(definition_id,)).fetchone()
        if row is None:
            raise ValueError("Unknown practice definition")
        data=json.loads(row["snapshot"])
        if data.get("version")!=1:
            raise ValueError("Unsupported practice definition version")
        return {**_summary(row),**data}


def inspect_definition(path,definition_id):
    """Administrative CLI report with IDs, but no fixed question answer keys."""
    result=read_definition(path,definition_id)
    result["fixed_question_ids"]=[q["id"] for q in result.pop("fixed_questions")]
    return result
