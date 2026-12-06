"""Replay initial selection opportunities without changing learner data."""
import csv
import json
import math
import random
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from .retention_selection import weighted_sample


def probabilities(data, classes, trials, rng):
    """Return marginal inclusion probabilities, respecting forced IDs and quotas."""
    weights = dict(data["eligible"])
    selected = data["selected"]
    required_names = set(data.get("required", ()))
    required = {qid for qid in weights if classes[qid][1] in required_names}
    if len(required) != len(required_names) or not required.issubset(selected):
        raise ValueError("Cannot reconstruct required questions")
    remaining = [qid for qid in weights if qid not in required]
    quotas = data.get("quotas")
    groups = [(remaining, len(selected)-len(required))] if quotas is None else [
        ([qid for qid in remaining if classes[qid][0] == cls],
         count-sum(classes[qid][0] == cls for qid in required))
        for cls, count in quotas.items()]
    if sum(n for _, n in groups) != len(selected)-len(required):
        raise ValueError("Invalid recorded quotas")
    result = {qid: 1.0 for qid in required}
    if data.get('mode') == 'coverage-first':
        priority = set(data['priority'])
        split = []
        for candidates, n in groups:
            fresh = [qid for qid in candidates if qid in priority]
            rest = [qid for qid in candidates if qid not in priority]
            k = min(n, len(fresh))
            result.update((qid, k/len(fresh)) for qid in fresh)
            split.append((rest, n-k))
        groups = split
    for candidates, n in groups:
        if not 0 <= n <= len(candidates):
            raise ValueError("Invalid recorded selection count")
        if n == 0 or n == len(candidates):
            result.update((qid, float(n != 0)) for qid in candidates)
        elif len({weights[qid] for qid in candidates}) == 1:
            result.update((qid, n/len(candidates)) for qid in candidates)
        else:
            hits = Counter()
            for _ in range(trials):
                hits.update(weighted_sample(candidates, n, weights, rng))
            result.update((qid, hits[qid]/trials) for qid in candidates)
    if result.keys() != weights.keys():
        raise ValueError("Incomplete recorded selection groups")
    return result


def selection_report(path, *, trials=1000, seed=42):
    if trials < 1:
        raise ValueError("Trials must be positive")
    rng = random.Random(seed)
    rows = {}
    used = skipped = 0
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        identities = {qid: (cls, official, revision) for qid, cls, official, revision in db.execute(
            "SELECT q.id,p.license_class,q.official_id,p.revision FROM question q JOIN pool p ON p.id=q.pool_id")}
        for (raw,) in db.execute("SELECT selection_telemetry FROM exam_session ORDER BY id"):
            if raw is None:
                skipped += 1
                continue
            data = json.loads(raw)
            if data.get("version") != 1 or any(qid not in identities for qid, _ in data["eligible"]):
                skipped += 1
                continue
            try:
                probs = probabilities(data, identities, trials, rng)
            except (ValueError, KeyError):
                skipped += 1
                continue
            used += 1
            selected = set(data["selected"])
            for qid, p in probs.items():
                cls, official, revision = identities[qid]
                row = rows.setdefault(qid, dict(revision_id=qid, license_class=cls,
                    official_id=official, revision=revision, opportunities=0,
                    observed=0, expected=0.0, variance=0.0))
                row["opportunities"] += 1
                row["observed"] += int(qid in selected)
                row["expected"] += p
                row["variance"] += p*(1-p)
    for row in rows.values():
        row["deviation"] = row["observed"]-row["expected"]
        # Descriptive standardized residual only; not a significance test.
        row["z"] = row["deviation"]/math.sqrt(row["variance"]) if row["variance"] > 0 else None
    return dict(sessions=used, skipped_sessions=skipped, trials=trials, seed=seed,
                questions=sorted(rows.values(), key=lambda r: (r["deviation"], r["revision_id"])))


def print_selection(report, format, stream):
    if format == "json":
        print(json.dumps(report, indent=2), file=stream)
        return
    fields = ["revision_id","license_class","official_id","revision","opportunities",
              "observed","expected","variance","deviation","z"]
    if format == "csv":
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(report["questions"])
        return
    print(f"Sessions replayed: {report['sessions']}; skipped: {report['skipped_sessions']}; trials: {report['trials']}; seed: {report['seed']}", file=stream)
    print("Revision ID  Question  Opportunities  Observed  Expected  Deviation  Residual", file=stream)
    for row in report["questions"]:
        z = "-" if row["z"] is None else f"{row['z']:.2f}"
        print(f"{row['revision_id']:11}  {row['official_id']:8}  {row['opportunities']:13}  "
              f"{row['observed']:8}  {row['expected']:8.2f}  {row['deviation']:9.2f}  {z:>8}", file=stream)
