"""Historical question difficulty, independent of current mastery status."""
import csv
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from statistics import median
from .retention import history


def summarize(evidence):
    """Use first attempt per session for difficulty; retain lifetime counts separately."""
    first = {}
    for event in evidence:
        first.setdefault(event.session_id, event)
    observations = list(first.values())
    n = len(observations)
    failures = sum(not e.qualifies for e in observations)
    measured = [e.elapsed_seconds for e in observations if e.timing_quality == "measured"]
    return dict(attempts=len(evidence), incorrect=sum(not e.correct for e in evidence),
                sessions=n, first_nonqualifying=failures,
                first_incorrect=sum(not e.correct for e in observations),
                difficulty=(failures+1)/(n+2),
                measured_first_attempts=len(measured),
                median_first_seconds=median(measured) if measured else None)


def difficulty_report(path):
    uri = Path(path).resolve().as_uri()+"?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        identities = db.execute("""SELECT DISTINCT q.id AS revision_id,q.official_id,
            p.license_class,p.revision FROM question q JOIN pool p ON p.id=q.pool_id
            JOIN exam_question e ON e.question_id=q.id
            JOIN attempt a ON a.session_id=e.session_id AND a.position=e.position""").fetchall()
        rows = [dict(row, **summarize(history(db,row["revision_id"]))) for row in identities]
    return dict(questions=sorted(rows,key=lambda row:(-row["difficulty"],-row["sessions"],row["revision_id"])))


def print_difficulty(report, format, stream):
    if format == "json":
        print(json.dumps(report,indent=2),file=stream)
        return
    fields = ["revision_id","official_id","license_class","revision","attempts","incorrect",
              "sessions","first_nonqualifying","first_incorrect","difficulty",
              "measured_first_attempts","median_first_seconds"]
    if format == "csv":
        writer = csv.DictWriter(stream,fieldnames=fields)
        writer.writeheader()
        writer.writerows(report["questions"])
        return
    print("Revision ID  Question  Sessions  First nonqualifying  Difficulty  Median seconds",file=stream)
    for row in report["questions"]:
        seconds = row["median_first_seconds"]
        timing = f"{seconds:.1f}" if seconds is not None else "n/a"
        print(f"{row['revision_id']:11}  {row['official_id']:8}  {row['sessions']:8}  "
              f"{row['first_nonqualifying']:19}  {row['difficulty']:10.3f}  {timing:>14}",file=stream)
