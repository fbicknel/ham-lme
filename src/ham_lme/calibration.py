"""Retrospective, pre-answer retention calibration."""
import csv
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from .retention import history
from .retention_state import reconstruct


def calibrate(evidence, policy):
    """Predict from prior evidence only, excluding initial acquisition and recovery."""
    prior = []
    last_at = None
    for event in evidence:
        state = reconstruct(prior, policy)
        at = max(event.answered_at, last_at) if last_at is not None else event.answered_at
        if state is not None and state.consecutive_failures == 0:
            yield state.estimated_retention(at, policy), int(event.qualifies)
        prior.append(event)
        last_at = at


def calibration_report(path, policy):
    bins = [dict(lower=i/10, upper=(i+1)/10, count=0,
                 predicted_sum=0.0, qualifying=0, squared_error=0.0)
            for i in range(10)]
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        ids = [r[0] for r in db.execute("""SELECT DISTINCT q.question_id
            FROM exam_question q JOIN attempt a
            ON a.session_id=q.session_id AND a.position=q.position""")]
        for qid in ids:
            for predicted, actual in calibrate(history(db, qid), policy):
                bucket = bins[min(9, max(0, int(predicted*10)))]
                bucket["count"] += 1
                bucket["predicted_sum"] += predicted
                bucket["qualifying"] += actual
                bucket["squared_error"] += (predicted-actual)**2
    total = sum(b["count"] for b in bins)
    error = sum(b["squared_error"] for b in bins)
    for b in bins:
        n = b["count"]
        b["predicted"] = b.pop("predicted_sum")/n if n else None
        b["observed"] = b["qualifying"]/n if n else None
        b["brier"] = b.pop("squared_error")/n if n else None
    return dict(count=total, brier=error/total if total else None,
                policy=dict(vars(policy)), bins=bins)


def print_calibration(report, format, stream):
    if format == "json":
        print(json.dumps(report, indent=2), file=stream)
        return
    fields = ["lower","upper","count","qualifying","predicted","observed","brier"]
    if format == "csv":
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(report["bins"])
        return
    def fmt(x):
        return "-" if x is None else f"{x:.3f}"
    print(f"Retrospective predictions: {report['count']}; Brier score: {fmt(report['brier'])}", file=stream)
    print("Probability bin  Count  Qualifying  Predicted  Observed  Brier", file=stream)
    for b in report["bins"]:
        print(f"{b['lower']:.1f}-{b['upper']:.1f}          {b['count']:5}  {b['qualifying']:10}  "
              f"{fmt(b['predicted']):>9}  {fmt(b['observed']):>8}  {fmt(b['brier']):>5}", file=stream)
