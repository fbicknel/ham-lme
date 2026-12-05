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


def retention_report(path, at, policy):
    """Project current review debt and summarize retained answer evidence."""
    from .retention import history
    from .retention_state import reconstruct
    from statistics import mean, median
    from math import ceil
    if at.tzinfo is None or at.utcoffset() is None:
        raise ValueError("Report timestamp must be timezone-aware")
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    rows = []
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        identities = db.execute("""SELECT DISTINCT q.id, q.official_id, p.license_class,
            p.revision, m.status FROM question q JOIN pool p ON p.id=q.pool_id
            JOIN exam_question e ON e.question_id=q.id
            JOIN attempt a ON a.session_id=e.session_id AND a.position=e.position
            LEFT JOIN question_mastery m ON m.question_id=q.id""").fetchall()
        for identity in identities:
            evidence = history(db, identity["id"])
            state = reconstruct(evidence, policy)
            mastered = identity["status"] == "mastered"
            measured = [e.elapsed_seconds for e in evidence if e.timing_quality == "measured"]
            row = dict(revision_id=identity["id"], official_id=identity["official_id"],
                       license_class=identity["license_class"], revision=identity["revision"],
                       status=identity["status"] or "unseen", attempts=len(evidence),
                       correct=sum(e.correct for e in evidence),
                       qualifying=sum(e.qualifies for e in evidence),
                       measured_attempts=len(measured),
                       median_seconds=median(measured) if measured else None,
                       interval_days=None, due_at=None, overdue_days=None,
                       elapsed_ratio=None, review_due=None)
            if state is not None and mastered:
                row.update(interval_days=state.interval_days, due_at=state.due_at.isoformat(),
                           overdue_days=max(0, (at-state.due_at).total_seconds()/86400),
                           elapsed_ratio=state.elapsed(at)/state.interval_days,
                           review_due=state.due(at))
            rows.append(row)
    debt = sorted(r["overdue_days"] for r in rows if r["review_due"])
    return dict(at=at.isoformat(), attempted_revisions=len(rows),
                scheduled=sum(r["review_due"] is not None for r in rows),
                due=len(debt), overdue_mean=mean(debt) if debt else None,
                overdue_median=median(debt) if debt else None,
                overdue_p95=debt[ceil(.95*len(debt))-1] if debt else None,
                overdue_max=max(debt) if debt else None,
                questions=sorted(rows, key=lambda r: (-(r["overdue_days"] or 0), r["revision_id"])))


def print_retention(report, format, stream):
    if format == "json":
        print(json.dumps(report, indent=2), file=stream)
        return
    fields = ["revision_id", "official_id", "license_class", "revision", "status",
              "attempts", "correct", "qualifying", "measured_attempts", "median_seconds",
              "interval_days", "due_at", "overdue_days", "elapsed_ratio", "review_due"]
    if format == "csv":
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(report["questions"])
        return
    print(f"As of {report['at']}: {report['due']} due / {report['scheduled']} scheduled", file=stream)
    def fmt(value):
        return "-" if value is None else f"{value:.2f}"
    print("Overdue days (due revisions only): " + ", ".join(
        f"{k}={fmt(report['overdue_'+k])}" for k in ("mean", "median", "p95", "max")), file=stream)
    print("Revision ID  Question  Attempts  Correct  Qualifying  Overdue days  Elapsed/interval", file=stream)
    for row in report["questions"]:
        print(f"{row['revision_id']:11}  {row['official_id']:8}  {row['attempts']:8}  "
              f"{row['correct']:7}  {row['qualifying']:10}  {fmt(row['overdue_days']):>12}  "
              f"{fmt(row['elapsed_ratio']):>16}", file=stream)
