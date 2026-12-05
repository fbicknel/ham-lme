"""Read-only initial selection opportunity analysis."""
import csv
import json
import sqlite3
from contextlib import closing
from pathlib import Path


def scheduling(path):
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        rows = {}
        sessions = unknown = 0
        for session in db.execute("SELECT id, selection_telemetry FROM exam_session"):
            if session["selection_telemetry"] is None:
                unknown += 1
                continue
            data = json.loads(session["selection_telemetry"])
            if data.get("version") != 1:
                unknown += 1
                continue
            sessions += 1
            selected = set(data["selected"])
            answered = {r[0] for r in db.execute(
                """SELECT DISTINCT q.question_id FROM exam_question q JOIN attempt a
                ON a.session_id=q.session_id AND a.position=q.position
                WHERE q.session_id=?""", (session["id"],))}
            for qid, weight in data["eligible"]:
                row = rows.setdefault(qid, dict(revision_id=qid, eligible=0,
                    selected=0, answered=0, missed=0, weight_sum=0.0))
                row["eligible"] += 1
                row["selected"] += int(qid in selected)
                row["answered"] += int(qid in selected and qid in answered)
                row["missed"] += int(qid not in selected)
                row["weight_sum"] += weight
        for qid, row in rows.items():
            identity = db.execute("""SELECT q.official_id,p.license_class,p.revision
                FROM question q JOIN pool p ON p.id=q.pool_id WHERE q.id=?""",
                (qid,)).fetchone()
            row.update(dict(identity) if identity else dict(official_id=None, license_class=None, revision=None))
            row["mean_weight"] = row.pop("weight_sum") / row["eligible"]
        return dict(sessions=sessions, unknown_sessions=unknown,
                    questions=sorted(rows.values(), key=lambda r: (-r["missed"], r["revision_id"])))


def print_scheduling(report, format, stream):
    if format == "json":
        print(json.dumps(report, indent=2), file=stream)
        return
    fields = ["revision_id", "official_id", "license_class", "revision",
              "eligible", "selected", "answered", "missed", "mean_weight"]
    if format == "csv":
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(report["questions"])
        return
    print(f"Sessions with telemetry: {report['sessions']}; unknown: {report['unknown_sessions']}", file=stream)
    print("Revision ID  Question  Eligible  Selected  Answered  Missed  Mean weight", file=stream)
    for row in report["questions"]:
        print(f"{row['revision_id']:11}  {row['official_id']:8}  {row['eligible']:8}  "
              f"{row['selected']:8}  {row['answered']:8}  {row['missed']:6}  {row['mean_weight']:11.2f}", file=stream)
