"""Deterministic retention projection from retained attempts."""
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from .retention_policy import RetentionPolicy


@dataclass(frozen=True)
class RetentionState:
    anchor: datetime
    interval_days: float
    consecutive_failures: int = 0

    @property
    def due_at(self):
        return self.anchor + timedelta(days=self.interval_days)

    def elapsed(self, at):
        return max(0.0, (at - self.anchor).total_seconds() / 86400)

    def due(self, at):
        return at >= self.due_at

    def estimated_retention(self, at, policy=RetentionPolicy()):
        return policy.retention(self.interval_days, self.elapsed(at))


def reconstruct(evidence, policy=RetentionPolicy()):
    """Replay insertion order; never infer initial mastery from ordinary answers.

    A failure episode starts with the first nonqualifying attempt after mastery.
    Only explicit adaptive mastery reacquisition closes that episode.
    """
    state = None
    checkpoint = None
    failed_at = None
    last_at = None
    for event in evidence:
        at = event.answered_at
        if at.tzinfo is None or at.utcoffset() is None:
            raise ValueError("Evidence timestamps must be timezone-aware")
        # Clock regressions cannot manufacture elapsed retention time.
        at = max(at, last_at) if last_at is not None else at
        last_at = at
        # Correct Practice is neutral until a retained mastery anchor exists,
        # and cannot close a failure episode. Incorrect Practice follows the
        # ordinary failure path (confidence is genuinely absent).
        if event.practice and event.correct:
            if state is not None and checkpoint is None:
                elapsed = state.elapsed(at)
                if elapsed >= max(state.interval_days, policy.min_positive_interval_days):
                    state = RetentionState(at, policy.successful_interval(state.interval_days, elapsed))
            continue
        mastered = event.qualifies and event.mastery_status == "mastered"
        if state is None:
            if mastered:
                state = RetentionState(at, policy.initial_review_interval_days)
            continue
        if not event.qualifies:
            if checkpoint is None:
                checkpoint, failed_at = state, at
            count = state.consecutive_failures + 1
            state = replace(state, consecutive_failures=count,
                            interval_days=policy.failed_interval(state.interval_days, count))
            continue
        if checkpoint is not None:
            if not mastered:
                continue
            if at - failed_at <= timedelta(days=policy.recovery_window_days):
                state = checkpoint
            else:
                state = RetentionState(at, state.interval_days)
            checkpoint = failed_at = None
            continue
        elapsed = state.elapsed(at)
        if elapsed >= max(state.interval_days, policy.min_positive_interval_days):
            state = RetentionState(at, policy.successful_interval(state.interval_days, elapsed))
    return state
