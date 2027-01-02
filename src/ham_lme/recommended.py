"""Experimental one-presentation selection for Recommended Learning only."""
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from .mastery import State, Status


DEFAULT_INTERVAL = 8


@dataclass(frozen=True)
class Coverage:
    """Segment position and most recent first encounter, in submitted answers."""

    interval: int = DEFAULT_INTERVAL
    answered: int = 0
    last_new: int = 0

    def __post_init__(self):
        if any(type(v) is not int for v in (self.interval, self.answered, self.last_new)):
            raise ValueError("Expected integer coverage settings")
        if self.interval < 2 or not 0 <= self.last_new <= self.answered:
            raise ValueError("Invalid coverage interval or position")

    @property
    def position(self):
        return self.answered + 1

    def submitted(self, *, was_new: bool):
        """Advance only after a successful submission, including a missed answer."""
        if type(was_new) is not bool:
            raise ValueError("Expected first-encounter flag")
        return Coverage(self.interval, self.position, self.position if was_new else self.last_new)


def next_recommended(
    coverage: Coverage,
    states: Mapping[int, State],
    *,
    unseen: Iterable[int],
    reviews: Iterable[int],
    fallback: Iterable[int] = (),
) -> int | None:
    """Choose from one eligible scope, preserving caller ranking within queues.

    Supply all in-scope states, including explicit State() for never-answered
    questions. The unseen ranking must reflect retained lifetime evidence.
    A missing mastery record alone cannot establish that a question is new.
    Reviews and fallback contain mastered IDs only. Never shorten spacing.
    """
    fresh = next((i for i in unseen if i in states and states[i].status == Status.UNSEEN), None)
    if fresh is not None and (not coverage.last_new or
                              coverage.position - coverage.last_new >= coverage.interval):
        return fresh

    ready = ((s.due or 0, i) for i, s in states.items()
             if s.status == Status.REINFORCING and
             (s.due is None or s.due <= coverage.position))
    earliest = min(ready, default=None)
    if earliest is not None:
        return earliest[1]

    for i in reviews:
        if i in states and states[i].status == Status.MASTERED:
            return i
    if fresh is not None:
        return fresh
    return next((i for i in fallback if i in states and states[i].status == Status.MASTERED), None)
