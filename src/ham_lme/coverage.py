"""Read-only coverage of the currently effective question repertoire."""
import csv
import json
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path


def _summarize(items):
    total = len(items)
    answered = sum(r["answered"] for r in items)
    allocated = sum(r['allocated'] for r in items)
    unexammed = sum(not (r['allocated'] or r['answered']) for r in items)
    return dict(population=total,answered=answered,unseen=total-answered,
                allocated=allocated, unallocated=total-allocated, unexammed=unexammed,
                allocated_coverage=allocated/total if total else None,
                coverage=answered/total if total else None)


def scoped_coverage_report(path, program_code, qualification_codes, *, synthetic=False, as_of=None):
    """Read-only coverage by qualification and distinct union, for any program."""
    from .catalog import eligible_memberships
    day = as_of or date.today().isoformat()
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        memberships = eligible_memberships(db, program_code, qualification_codes,
                                           as_of=day, synthetic=synthetic)
        by_id = {}
        for code, ids in memberships.items():
            for qid in ids:
                by_id.setdefault(qid, []).append(code)
        allocated = {r[0] for r in db.execute("""
            SELECT question_id FROM adaptive_candidate WHERE initial=1
            UNION
            SELECT question_id FROM exam_question
            WHERE NOT EXISTS (SELECT 1 FROM adaptive_exam
                WHERE adaptive_exam.session_id=exam_question.session_id)
        """)}
        answered = {r[0] for r in db.execute("""
            SELECT DISTINCT e.question_id FROM exam_question e JOIN attempt a
                ON a.session_id=e.session_id AND a.position=e.position
        """)}
        rows = []
        for row in db.execute("""
            SELECT q.id AS revision_id,q.official_id,p.revision
            FROM question q JOIN pool p ON p.id=q.pool_id
            WHERE p.program_code=? AND p.synthetic=? ORDER BY q.id
        """, (program_code, int(synthetic))):
            qid = row["revision_id"]
            if qid in by_id:
                rows.append(dict(row, qualifications=by_id[qid],
                                 answered=int(qid in answered), allocated=int(qid in allocated)))
    return dict(program=program_code, as_of=day, synthetic=synthetic,
                **_summarize(rows),
                qualifications={code: _summarize([r for r in rows if code in r["qualifications"]])
                                for code in memberships}, questions=rows)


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
            ), allocated AS (
                SELECT question_id FROM adaptive_candidate WHERE initial=1
                UNION
                SELECT question_id FROM exam_question
                WHERE NOT EXISTS (SELECT 1 FROM adaptive_exam
                    WHERE adaptive_exam.session_id=exam_question.session_id)
            ), answered AS (
                SELECT DISTINCT e.question_id FROM exam_question e JOIN attempt a
                    ON a.session_id=e.session_id AND a.position=e.position
            )
            SELECT q.id AS revision_id,q.official_id,p.license_class,p.revision,
                CASE WHEN a.question_id IS NULL THEN 0 ELSE 1 END AS answered,
                CASE WHEN al.question_id IS NULL THEN 0 ELSE 1 END AS allocated
            FROM question q JOIN eligible p ON p.id=q.pool_id
            LEFT JOIN allocated al ON al.question_id=q.id
            LEFT JOIN answered a ON a.question_id=q.id
            WHERE p.rank=1 AND q.withdrawn=0 ORDER BY p.license_class,q.official_id
        """,(int(synthetic),day,day,*classes))]
    return dict(as_of=day,synthetic=synthetic,**_summarize(rows),
                classes={c:_summarize([r for r in rows if r["license_class"]==c]) for c in classes},
                questions=rows)


def print_coverage(report, format, stream):
    if format == "json":
        print(json.dumps(report,indent=2),file=stream)
    elif format == "csv":
        writer = csv.DictWriter(stream,fieldnames=["revision_id","official_id","license_class","revision","answered","allocated"])
        writer.writeheader()
        writer.writerows(report["questions"])
    else:
        print(f"Repertoire coverage as of {report['as_of']}",file=stream)
        for label,row in [("Total",report),*report["classes"].items()]:
            pct = "n/a" if row["coverage"] is None else f"{row['coverage']:.1%}"
            apct = 'n/a' if row['allocated_coverage'] is None else f"{row['allocated_coverage']:.1%}"
            print(f"{label}: {row['answered']}/{row['population']} answered ({pct}); {row['unseen']} unpracticed; {row['allocated']}/{row['population']} allocated ({apct}); {row['unexammed']} unexamined",file=stream)
