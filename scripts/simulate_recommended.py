"""Offline comparison with synthetic learners. Run from an installed checkout."""
from collections import Counter
import random
from statistics import mean

from ham_lme.mastery import State, Status, transition
from ham_lme.recommended import Coverage, next_recommended


def simulate(interval, seed, budget=100):
    """Compare equal presentation budgets using separate streams per activity."""
    rng = {key: random.Random(f"{seed}/{key}") for key in ("new", "review", "drill")}
    rates = {"new": 0.55, "review": 0.90, "drill": 0.95}
    fresh = range(budget)
    reviews = range(budget, 2 * budget)
    states = {i: State() for i in fresh}
    states.update({i: State(Status.MASTERED) for i in reviews})
    states.update({-i: State(Status.REINFORCING) for i in range(1, 6)})
    coverage = Coverage(interval)
    counts = Counter()
    for _ in range(budget):
        qid = next_recommended(coverage, states, unseen=fresh,
                               reviews=reviews[counts["review"]:])
        old = states[qid]
        kind = {Status.UNSEEN: "new", Status.REINFORCING: "drill",
                Status.MASTERED: "review"}[old.status]
        passed = rng[kind].random() < rates[kind]
        states[qid] = transition(old, passed, "C", coverage.position)
        counts[kind] += 1
        coverage = coverage.submitted(was_new=kind == "new")
    counts["open"] = sum(s.status in (Status.REINFORCING, Status.DEFERRED)
                         for s in states.values())
    return counts


if __name__ == "__main__":
    print("Interval    New    Review    Drill    Open at end")
    for interval in (4, 6, 8, 10):
        runs = [simulate(interval, seed) for seed in range(100)]
        print(f"{interval:8}", *(f"{mean(r[k] for r in runs):8.1f}"
                                 for k in ("new", "review", "drill", "open")))
