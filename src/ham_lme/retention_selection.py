"""Read-only review eligibility for selection."""
from .retention import history
from .retention_state import reconstruct
from .retention_policy import RetentionPolicy


def due_reviews(db, question_ids, at, policy=RetentionPolicy()):
    """Return due deadlines for exact revisions with retained mastery evidence."""
    result = {}
    for qid in question_ids:
        state = reconstruct(history(db, qid), policy)
        if state is not None and state.due(at):
            result[qid] = state.due_at
    return result


class NoEligibleQuestions(ValueError):
    """A focused population is empty."""


def focused_ids(db, question_ids, at, policy=RetentionPolicy(), *, weak=False, due=False):
    """Rank distinct eligible revisions, weak first, then oldest review deadline."""
    ids = tuple(dict.fromkeys(question_ids))
    states = {r["question_id"]: r["status"] for r in db.execute(
        "SELECT question_id,status FROM question_mastery")}
    weak_ids = [qid for qid in ids if states.get(qid) in ("reinforcing", "deferred")]
    deadlines = due_reviews(db, (qid for qid in ids
        if states.get(qid) == "mastered"), at, policy) if due else {}
    return (weak_ids if weak else []) + sorted(deadlines, key=deadlines.get)


def selection_weights(db, ids, at, policy=RetentionPolicy()):
    states = {r["question_id"]: r["status"] for r in db.execute(
        "SELECT question_id,status FROM question_mastery")}
    weights = {}
    for qid in dict.fromkeys(ids):
        status = states.get(qid)
        weight = policy.regular_weight
        if status in ("reinforcing", "deferred"):
            weight = policy.weak_weight
        elif status == "mastered":
            state = reconstruct(history(db, qid), policy)
            if state is not None and state.due(at):
                weight = policy.due_weight * min(policy.overdue_multiplier_cap,
                    state.elapsed(at) / state.interval_days)
        weights[qid] = weight
    return weights


def weighted_sample(items, count, weights, rng, *, key=lambda item: item):
    """Weighted random sampling without replacement, in draw order."""
    remaining = list(items)
    result = []
    for _ in range(count):
        index = rng.choices(range(len(remaining)),
                            weights=[weights[key(item)] for item in remaining], k=1)[0]
        result.append(remaining.pop(index))
    return result
