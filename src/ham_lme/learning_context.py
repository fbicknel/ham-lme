"""Program context shared by Learning entry points."""
from contextlib import closing
from dataclasses import dataclass
from . import catalog
from .database import connect
from .program_scope import active_scope, program_scope


@dataclass(frozen=True)
class LearningContext:
    program_code: str
    label: str
    multi_qualification: bool
    qualifications: tuple[catalog.Qualification, ...]


def read_context(path, program_code=None):
    with closing(connect(path)) as db:
        db.execute("BEGIN")
        scope = active_scope(db) if program_code is None else program_scope(db,program_code)
        label = next(p.label for p in catalog.programs(db) if p.code==scope.program_code)
        return LearningContext(scope.program_code,label,scope.multi_qualification,
                               tuple(catalog.qualifications(db,scope.program_code)))


def resolve_qualifications(context, explicit=None):
    if explicit is None:
        codes = tuple(q.code for q in context.qualifications)
        if not codes:
            raise ValueError("Program has no qualifications")
        if len(codes)>1 and not context.multi_qualification:
            raise ValueError("Select one qualification with --qualifications")
        return codes
    codes = tuple(c.strip() for c in explicit.split(","))
    if any(not c for c in codes):
        raise ValueError("Select valid qualification codes")
    return codes
