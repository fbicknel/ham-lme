"""Explicit CSV choice-import adapter; not a public exchange specification."""
import csv
from dataclasses import dataclass
from io import StringIO
from .pool_ingest import ChoiceQuestionRecord, SourceRevision

REQUIRED = ("question_id","question_revision","wording","answer_kind","choice_id","choice_text","correct")
OPTIONAL = ("source_reference","shuffle_safe","status")


def _boolean(value,field):
    if value not in ("true","false"):
        raise ValueError(f"{field} must be true or false")
    return value=="true"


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
        try:
            reader=csv.DictReader(StringIO(raw.decode("utf-8-sig"),newline=""),strict=True)
            fields=reader.fieldnames or []
            if (len(fields)!=len(set(fields)) or not set(REQUIRED)<=set(fields)
                    or not set(fields)<=set(REQUIRED+OPTIONAL)):
                raise ValueError("Invalid CSV choice-import header")
            groups={}
            for row in reader:
                if None in row or any(v is None for v in row.values()):
                    raise ValueError(f"Malformed CSV row at line {reader.line_num}")
                qid=row["question_id"]
                metadata=(row["question_revision"],row["wording"],row["answer_kind"],
                          row.get("source_reference") or f"CSV question {qid}",
                          _boolean(row.get("shuffle_safe") or "false","shuffle_safe"),
                          row.get("status") or "active")
                if qid not in groups:
                    groups[qid]=(metadata,[],[])
                original,choices,correct=groups[qid]
                if metadata!=original:
                    raise ValueError(f"Inconsistent metadata for CSV question {qid}")
                choices.append((row["choice_id"],row["choice_text"]))
                if _boolean(row["correct"],"correct"):
                    correct.append(row["choice_id"])
        except (csv.Error,UnicodeError) as exc:
            raise ValueError("Invalid UTF-8 CSV choice document: "+str(exc)) from exc
        questions=tuple(ChoiceQuestionRecord(qid,rev,wording,tuple(choices),kind,
                        tuple(correct),reference,shuffle,status)
                        for qid,((rev,wording,kind,reference,shuffle,status),choices,correct) in groups.items())
        return SourceRevision(self.namespace,self.revision,location,questions,
                              self.kind,self.divisible,self.effective_from,self.effective_to)
