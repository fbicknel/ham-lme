"""Explicit CSV choice-import adapter; not a public exchange specification."""
import csv
from collections import Counter
from dataclasses import dataclass
from io import StringIO
from .pool_ingest import ChoiceQuestionRecord, SourceRevision, _validate_question
from . import source_limits as limits

REQUIRED = ("question_id","question_revision","wording","answer_kind","choice_id","choice_text","correct")
OPTIONAL = ("source_reference","shuffle_safe","status")


def _control(value):
    # Ignore incidental horizontal padding only in schema/control fields.
    # Never trim stable IDs, question text or answer text.
    return value.strip(" \t")


def _physical_lines(decoded):
    for number,line in enumerate(StringIO(decoded,newline=""),1):
        if number>limits.MAX_PHYSICAL_LINES or len(line)>limits.MAX_PHYSICAL_LINE:
            raise ValueError(f"CSV line {number}: physical line limit exceeded")
        yield line


def _header(fields):
    if not fields:
        raise ValueError("CSV header is missing. Expected: "+",".join(REQUIRED))
    fields = [_control(f) for f in fields]
    counts = Counter(fields)
    missing = [f for f in REQUIRED if f not in counts]
    unexpected = [f for f in counts if f not in REQUIRED+OPTIONAL]
    duplicate = [f for f,n in counts.items() if n>1]
    problems = []
    if missing:
        problems.append("Missing required columns: "+", ".join(missing))
    if unexpected:
        problems.append("Unexpected columns: "+", ".join(repr(f) for f in unexpected))
    if duplicate:
        problems.append("Duplicate columns: "+", ".join(repr(f) for f in duplicate))
    if problems:
        if len(fields)==1 and any(c in fields[0] for c in ";\t"):
            problems.append("Use commas as the field delimiter, not semicolons or tabs")
        raise ValueError("Invalid CSV choice-import header (line 1). "+"; ".join(problems)+
                         ". Expected required columns: "+",".join(REQUIRED))
    return fields


def _boolean(value,field):
    token = _control(value)
    if token not in ("true","false"):
        raise ValueError(f"Column {field}: expected lowercase true or false, found {value!r}")
    return token=="true"


@dataclass(frozen=True)
class CSVMetadata:
    namespace: str
    revision: str
    kind: str = "practice"
    divisible: bool = False
    effective_from: str | None = None
    effective_to: str | None = None

    def __call__(self,raw,location):
        """Group one row per choice by stable question ID, preserving source order."""
        if not isinstance(raw,bytes) or len(raw)>limits.MAX_SOURCE_BYTES:
            raise ValueError("Invalid or oversized CSV document")
        try:
            decoded = raw.decode("utf-8-sig")
        except UnicodeError as exc:
            raise ValueError(f"Invalid UTF-8 CSV document: {exc}") from exc
        reader=csv.reader(_physical_lines(decoded),strict=True)
        groups={}
        try:
            fields=_header(next(reader,None))
            for record,values in enumerate(reader,1):
                line=reader.line_num
                if record>limits.MAX_ROWS:
                    raise ValueError(f"CSV line {line}: record count limit exceeded")
                if not values:
                    continue
                if len(values)!=len(fields):
                    raise ValueError(f"CSV line {line}: expected {len(fields)} columns, found {len(values)}. Check delimiters and quoting.")
                row=dict(zip(fields,values))
                qid=row["question_id"]
                try:
                    for field in ("question_id","question_revision","choice_id"):
                        value=row[field]
                        if value!=value.strip():
                            raise ValueError(f"Column {field}: surrounding whitespace is not allowed in a stable identity: {value!r}")
                    for field in ("question_id","question_revision","choice_id"):
                        limits.check_text(row[field],field,identifier=True)
                    for field in ("wording","choice_text"):
                        limits.check_text(row[field],field)
                    if row.get("source_reference"):
                        limits.check_text(row["source_reference"],"source_reference")
                    metadata=(row["question_revision"],row["wording"],_control(row["answer_kind"]),
                              row.get("source_reference") or f"CSV question {qid}",
                              _boolean(_control(row.get("shuffle_safe","")) or "false","shuffle_safe"),
                              _control(row.get("status","")) or "active")
                    correct=_boolean(row["correct"],"correct")
                except ValueError as exc:
                    raise ValueError(f"CSV line {line}, question {qid!r}: {exc}") from exc
                if qid not in groups:
                    if len(groups)>=limits.MAX_QUESTIONS:
                        raise ValueError(f"CSV line {line}: question count limit exceeded")
                    groups[qid]=(line,metadata,[],[])
                first,original,choices,key=groups[qid]
                if metadata!=original:
                    labels=("question_revision","wording","answer_kind","source_reference","shuffle_safe","status")
                    changed=[f for f,a,b in zip(labels,original,metadata) if a!=b]
                    raise ValueError(f"CSV line {line}, question {qid!r}: inconsistent metadata in "+
                                     ", ".join(changed)+f" (first record ends at line {first})")
                if len(choices)>=limits.MAX_CHOICES:
                    raise ValueError(f"CSV line {line}, question {qid!r}: choice count limit exceeded")
                choices.append((row["choice_id"],row["choice_text"]))
                if correct:
                    key.append(row["choice_id"])
        except csv.Error as exc:
            raise ValueError(f"Invalid CSV syntax near line {reader.line_num}: {exc}") from exc
        if not groups:
            raise ValueError("CSV contains a header but no question rows")
        questions=[]
        for qid,(line,(rev,wording,kind,reference,shuffle,status),choices,key) in groups.items():
            question=ChoiceQuestionRecord(qid,rev,wording,tuple(choices),kind,
                                          tuple(key),reference,shuffle,status)
            try:
                _validate_question(question)
            except ValueError as exc:
                raise ValueError(f"CSV question {qid!r} (first record ends at line {line}): {exc}") from exc
            questions.append(question)
        return SourceRevision(self.namespace,self.revision,location,tuple(questions),
                              self.kind,self.divisible,self.effective_from,self.effective_to)
