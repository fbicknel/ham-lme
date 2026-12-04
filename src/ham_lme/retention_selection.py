"""Read-only review eligibility for selection."""
from .retention import history
from .retention_state import reconstruct


def due_reviews(db, question_ids, at):
    """Return due deadlines for exact revisions with retained mastery evidence."""
    result = {}
    for qid in question_ids:
        state = reconstruct(history(db, qid))
        if state is not None and state.due(at):
            result[qid] = state.due_at
    return result
