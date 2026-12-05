"""Read-only coverage of the currently effective question repertoire."""
import csv
import json
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path


def coverage_report(path, classes=("T","G","E"), *, synthetic=False, as_of=None):
    classes = tuple(dict.fromkeys(classes))
    if not classes or any(c not in "TGE" or len(c)!=1 for c in classes):
        raise ValueError("Select valid license classes")
    day = as_of or date.today().isoformat()
    marks = ",".join("?" for _ in classes)
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri,uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        rows = [dict(row) for row in db.execute(f"""
            WITH eligible AS (
                SELECT *, row_number() OVER (
                    PARTITION BY license_class ORDER BY effective_from DESC,id DESC
                ) AS rank FROM pool
                WHERE synthetic=? AND effective_from<=? AND effective_to>=?
                    AND license_class IN ({marks})
            ), answered AS (
                SELECT DISTINCT e.question_id FROM exam_question e JOIN attempt a
                    ON a.session_id=e.session_id AND a.position=e.position
            )
            SELECT q.id AS revision_id,q.official_id,p.license_class,p.revision,
                CASE WHEN a.question_id IS NULL THEN 0 ELSE 1 END AS answered
            FROM question q JOIN eligible p ON p.id=q.pool_id
            LEFT JOIN answered a ON a.question_id=q.id
            WHERE p.rank=1 AND q.withdrawn=0 ORDER BY p.license_class,q.official_id
        """,(int(synthetic),day,day,*classes))]
    def summarize(items):
        total = len(items)
        answered = sum(r["answered"] for r in items)
        return dict(population=total,answered=answered,unseen=total-answered,
                    coverage=answered/total if total else None)
    return dict(as_of=day,synthetic=synthetic,**summarize(rows),
                classes={c:summarize([r for r in rows if r["license_class"]==c]) for c in classes},
                questions=rows)


def print_coverage(report, format, stream):
    if format == "json":
        print(json.dumps(report,indent=2),file=stream)
    elif format == "csv":
        writer = csv.DictWriter(stream,fieldnames=["revision_id","official_id","license_class","revision","answered"])
        writer.writeheader()
        writer.writerows(report["questions"])
    else:
        print(f"Repertoire coverage as of {report['as_of']}",file=stream)
        for label,row in [("Total",report),*report["classes"].items()]:
            pct = "n/a" if row["coverage"] is None else f"{row['coverage']:.1%}"
            print(f"{label}: {row['answered']}/{row['population']} answered ({pct}); {row['unseen']} unseen",file=stream)
