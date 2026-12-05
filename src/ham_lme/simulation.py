"""Isolated virtual-time experiment for initial review selection."""
from datetime import datetime, timedelta, timezone
from dataclasses import asdict
import random
from statistics import mean
from .retention_policy import RetentionPolicy
from .retention_state import reconstruct
from .retention import Evidence
from .retention_selection import weighted_sample


def simulate(*, days=180, population=100, daily=10, seed=42,
             strategy="weighted", policy=RetentionPolicy(), learner_interval=5.0, heterogeneous=False):
    """Start with mastered synthetic revisions; model one review per draw.

    Synthetic successful answers reset the learner's independent forgetting
    clock. Failures are followed by idealized immediate mastery recovery.
    This is not a simulation of the full adaptive examination scheduler.
    """
    if days < 1 or population < 1 or not 1 <= daily <= population:
        raise ValueError("Require positive days and 1 <= daily <= population")
    if strategy not in ("weighted", "uniform"):
        raise ValueError("Unknown strategy")
    from math import isfinite
    if not isfinite(learner_interval) or learner_interval <= 0:
        raise ValueError("Learner interval must be positive")
    rng = random.Random(seed)
    outcomes = random.Random(seed+1)
    start = datetime(2000, 1, 1, tzinfo=timezone.utc)
    ids = list(range(population))
    groups = {i: ('hard' if i%3 == 0 else 'medium' if i%3 == 1 else 'easy') for i in ids}
    factors = {'hard': .5, 'medium': 1.0, 'easy': 2.0}
    intervals = {i: learner_interval*(factors[groups[i]] if heterogeneous else 1) for i in ids}
    correct_counts = dict.fromkeys(ids, 0)
    def event(day, correct, mastered):
        return Evidence(day, 0, start+timedelta(days=day), correct, "C",
                        1.0, "measured", "mastered" if mastered else "reinforcing",
                        4 if mastered else 0)
    histories = {i:[event(0, True, True)] for i in ids}
    states = {i:reconstruct(histories[i], policy) for i in ids}
    anchors = dict.fromkeys(ids, 0)
    counts = dict.fromkeys(ids, 0)
    qualifying = 0
    due_opportunities = due_selected = 0
    daily_debt = []
    max_gap = 0
    debt_streak = dict.fromkeys(ids, 0)
    max_debt_streak = 0
    due_successes = due_failures = due_discharged = 0
    for day in range(1, days+1):
        at = start+timedelta(days=day)
        due = {i for i in ids if states[i].due(at)}
        due_opportunities += len(due)
        daily_debt.append(len(due))
        for i in ids:
            debt_streak[i] = debt_streak[i]+1 if i in due else 0
        max_debt_streak = max(max_debt_streak, max(debt_streak.values()))
        weights = {i:policy.due_weight*min(policy.overdue_multiplier_cap,
                   states[i].elapsed(at)/states[i].interval_days)
                   if i in due else policy.regular_weight for i in ids}
        chosen = weighted_sample(ids, daily, weights, rng) if strategy == "weighted" else rng.sample(ids, daily)
        due_selected += len(due.intersection(chosen))
        # One independent uniform variate per revision/day, shared across strategies.
        draws = {i:outcomes.random() for i in ids}
        for i in chosen:
            correct = draws[i] < 0.8**((day-anchors[i])/intervals[i])
            qualifying += int(correct)
            correct_counts[i] += int(correct)
            max_gap = max(max_gap, day-anchors[i])
            if i in due:
                due_successes += int(correct)
                due_failures += int(not correct)
            counts[i] += 1
            histories[i].append(event(day, correct, correct))
            if not correct:
                histories[i].append(event(day, True, True))
            states[i] = reconstruct(histories[i], policy)
            if i in due and not states[i].due(at):
                due_discharged += 1
                debt_streak[i] = 0
            anchors[i] = day
    at = start+timedelta(days=days)
    overdue = [max(0.0,(at-states[i].due_at).total_seconds()/86400) for i in ids]
    max_gap = max(max_gap, max(days-anchors[i] for i in ids))
    final_debt = sorted(x for x in overdue if x > 0)
    from math import ceil
    retention = {i:0.8**((days-anchors[i])/intervals[i]) for i in ids}
    cohorts = {}
    for group in factors:
        members = [i for i in ids if groups[i] == group]
        if members:
            reviews = sum(counts[i] for i in members)
            cohorts[group] = dict(population=len(members), interval=intervals[members[0]],
                reviews=reviews, reviews_per_question=reviews/len(members),
                qualifying_rate=sum(correct_counts[i] for i in members)/reviews if reviews else None,
                population_retention=mean(retention[i] for i in members),
                final_due=sum(states[i].due(at) for i in members),
                never_reviewed=sum(counts[i]==0 for i in members))
    return dict(heterogeneous=heterogeneous, cohorts=cohorts, max_presentation_gap_days=max_gap,
                max_due_streak_days=max_debt_streak,
                due_successes=due_successes, due_failures=due_failures,
                due_discharged=due_discharged,
                mean_final_overdue_days=mean(final_debt) if final_debt else 0.0,
                p95_final_overdue_days=final_debt[ceil(.95*len(final_debt))-1] if final_debt else 0.0,
                population_retention=mean(retention.values()),
                strategy=strategy, seed=seed, days=days, population=population,
                daily=daily, learner_interval=learner_interval, policy=asdict(policy),
                reviews=days*daily, qualifying=qualifying,
                qualifying_rate=qualifying/(days*daily),
                due_opportunities=due_opportunities, due_selected=due_selected,
                mean_daily_due=mean(daily_debt), final_due=sum(states[i].due(at) for i in ids),
                max_overdue_days=max(overdue), never_reviewed=sum(n==0 for n in counts.values()),
                min_reviews=min(counts.values()), max_reviews=max(counts.values()))


def compare(*, runs=5, seed=42, policy=RetentionPolicy(), alternative=None, **kwargs):
    """Paired synthetic experiments; summarize variation across independent seeds."""
    from statistics import stdev
    if runs < 1:
        raise ValueError("Runs must be positive")
    scenarios = {"uniform": ("uniform", policy), "weighted": ("weighted", policy)}
    if alternative is not None:
        scenarios["alternative"] = ("weighted", alternative)
    metrics = ("qualifying_rate", "mean_daily_due", "final_due",
               "max_overdue_days", "never_reviewed", "min_reviews", "max_reviews",
               "max_presentation_gap_days", "max_due_streak_days", "due_successes",
               "due_failures", "due_discharged", "mean_final_overdue_days",
               "p95_final_overdue_days", "population_retention")
    results = {name: [] for name in scenarios}
    for i in range(runs):
        # Outcome RNG uses seed+1, so avoid overlapping adjacent seed pairs.
        run_seed = seed + 2*i
        for name, (strategy, p) in scenarios.items():
            results[name].append(simulate(seed=run_seed, strategy=strategy, policy=p, **kwargs))
    def summarize(values):
        return dict(mean=mean(values), minimum=min(values), maximum=max(values),
                    sd=stdev(values) if len(values)>1 else None)
    summaries = {}
    differences = {}
    for name, rows in results.items():
        summaries[name] = {m:summarize([r[m] for r in rows]) for m in metrics}
        if name != "weighted":
            differences[name+"_minus_weighted"] = {
                m:summarize([a[m]-b[m] for a,b in zip(rows, results["weighted"])])
                for m in metrics}
    cohort_summary = {}
    if kwargs.get("heterogeneous"):
        for name, rows in results.items():
            cohort_summary[name] = {group: {
                metric:summarize([row["cohorts"][group][metric] for row in rows
                                  if row["cohorts"][group][metric] is not None])
                if any(row["cohorts"][group][metric] is not None for row in rows) else None
                for metric in ("reviews_per_question", "population_retention", "qualifying_rate", "final_due", "never_reviewed")}
                for group in rows[0]["cohorts"]}
    return dict(cohort_summary=cohort_summary, runs=runs, seeds=[seed+2*i for i in range(runs)],
                scenarios=results, summary=summaries, paired_differences=differences)


def print_comparison(report, stream):
    """Compact human-readable summary of paired experiments."""
    print(f"Runs: {report['runs']}; seeds: {', '.join(map(str, report['seeds']))}", file=stream)
    names = list(report["summary"])
    print(f"{'Metric':32}" + "".join(f"{name:>15}" for name in names), file=stream)
    for metric in report["summary"][names[0]]:
        print(f"{metric:32}" + "".join(
            f"{report['summary'][name][metric]['mean']:15.3f}" for name in names), file=stream)
    for name, groups in report.get("cohort_summary", {}).items():
        print(f"\n{name} difficulty cohorts:", file=stream)
        for group, metrics in groups.items():
            print(f"  {group}: " + ", ".join(f"{k}={v['mean']:.3f}" if v else f"{k}=n/a"
                for k,v in metrics.items()), file=stream)
    print("Values are means across seeds; retention and qualifying rates are fractions.", file=stream)


def validate(*, runs=3, seed=42, days=90, population=100, learner_interval=5.0, heterogeneous=False):
    """Exercise three study budgets and check deterministic accounting invariants."""
    if population < 4:
        raise ValueError("Validation requires at least four questions")
    budgets = {"constrained": max(1, population//25),
               "moderate": max(1, population//10),
               "ample": population}
    workloads = {}
    violations = []
    for name, daily in budgets.items():
        report = compare(runs=runs, seed=seed, days=days, population=population,
                         daily=daily, learner_interval=learner_interval, heterogeneous=heterogeneous)
        workloads[name] = dict(daily=daily, report=report)
        for strategy, rows in report["scenarios"].items():
            for row in rows:
                checks = {
                    "review budget": row["reviews"] == days*daily,
                    "qualifying bounds": 0 <= row["qualifying"] <= row["reviews"],
                    "due accounting": row["due_successes"]+row["due_failures"] == row["due_selected"],
                    "discharge bounds": 0 <= row["due_discharged"] <= row["due_selected"] <= row["due_opportunities"],
                    "coverage bounds": 0 <= row["never_reviewed"] <= population,
                    "retention bounds": 0 <= row["population_retention"] <= 1,
                    "gap bounds": 1 <= row["max_presentation_gap_days"] <= days,
                    "full coverage": daily != population or (
                        row["min_reviews"] == row["max_reviews"] == days
                        and row["max_presentation_gap_days"] == 1
                        and row["population_retention"] == 1),
                }
                for check, passed in checks.items():
                    if not passed:
                        violations.append(dict(workload=name, strategy=strategy,
                                               seed=row["seed"], check=check))
    return dict(passed=not violations, violations=violations, workloads=workloads)


def print_validation(report, stream):
    print("Simulation accounting invariants: " + ("PASS" if report["passed"] else "FAIL"), file=stream)
    for name, workload in report["workloads"].items():
        print(f"\n{name.capitalize()} workload: {workload['daily']} reviews/day", file=stream)
        print_comparison(workload["report"], stream)
    for violation in report["violations"]:
        print(violation, file=stream)
