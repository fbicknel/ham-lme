"""Local answer-order policy; official source text is never changed."""
import re
from contextlib import closing
from .database import connect

POSITION = re.compile(
    r"\b(?:all|none|both|any|some|one|two|three)\s+of\s+(?:the\s+)?(?:above|below|preceding)\b"
    r"|\b(?:above|below|preceding|following)\s+(?:answers?|choices?|options?)\b"
    r"|\b(?:answers?|choices?|options?)\s+(?:above|below|preceding|following)\b"
    r"|\b(?:all|none|both|any|some|one|two|three)\s+(?:the\s+)?(?:above|below)\b"
    r"|\b(?:answers?|choices?|options?)\s+(?:[A-D]\b|[1-4]\b)"
    r"|\b(?:both|either|neither)\s+[A-D]\s+(?:and|or|nor)\s+[A-D]\b"
    r"|\b[A-D]\s*(?:and|or|&|,)\s*[A-D]\b"
    r"|\b(?:first|second|third|fourth|last)\s+(?:answers?|choices?|options?)\b",
    re.I,
)

def shuffle_safe(wording, choices):
    """Conservative heuristic for explicit positional answer dependencies."""
    # Ordinary 'which of the following' in the stem is not a dependency.
    stem = re.sub(r"\b(?:which|what|one|any|all)\s+of\s+the\s+following\b", "", wording, flags=re.I)
    stem = re.sub(r"\bthe following\b", "", stem, flags=re.I)
    return not any(POSITION.search(text) for text in [stem, *(c[1] for c in choices)])

def audit(path, *, commit=False):
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE" if commit else "BEGIN")
        pools = {}
        changes = []
        protected = []
        for row in db.execute("""
            SELECT q.id,q.official_id,q.wording,q.shuffle_safe,p.license_class,p.revision
            FROM question q JOIN pool p ON p.id=q.pool_id
            WHERE p.synthetic=0 AND p.license_class IS NOT NULL AND q.withdrawn=0 ORDER BY p.id,q.official_id
        """):
            choices = list(db.execute("SELECT letter,wording FROM choice WHERE question_id=? ORDER BY letter", (row["id"],)))
            if len(choices) != 4:
                raise ValueError(f"Invalid choices for {row['official_id']}")
            safe = int(shuffle_safe(row["wording"], choices))
            key = f"{row['license_class']} {row['revision']}"
            counts = pools.setdefault(key, {"safe":0,"protected":0,"changes":0})
            counts["safe" if safe else "protected"] += 1
            item = {"pool":key,"official_id":row["official_id"],"old":row["shuffle_safe"],"new":safe}
            if not safe:
                protected.append(dict(item, question=row["wording"], answers=[list(c) for c in choices]))
            if safe != row["shuffle_safe"]:
                changes.append(item)
                counts["changes"] += 1
                if commit:
                    db.execute("UPDATE question SET shuffle_safe=? WHERE id=?", (safe,row["id"]))
        return {"committed":commit,"pools":pools,"change_count":len(changes),"changes":changes,"protected":protected}
