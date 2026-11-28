"""Pure adaptive mastery transitions; positions are one-based presentations."""
from dataclasses import dataclass, replace
from enum import Enum


class Status(str, Enum):
    UNSEEN = "unseen"
    REINFORCING = "reinforcing"
    MASTERED = "mastered"
    DEFERRED = "deferred"


@dataclass(frozen=True)
class Policy:
    backoff: tuple[int, ...] = (1, 2, 4, 8)
    max_cycles: int | None = 2

    def __post_init__(self):
        if not self.backoff or any(type(n) is not int or n < 1 for n in self.backoff):
            raise ValueError("Backoff must contain positive integers")
        if self.max_cycles is not None and (
            type(self.max_cycles) is not int or self.max_cycles < 1
        ):
            raise ValueError("Cycle limit must be positive or None")
        object.__setattr__(self, "backoff", tuple(self.backoff))


@dataclass(frozen=True)
class State:
    status: Status = Status.UNSEEN
    level: int = 0
    failed_cycles: int = 0
    due: int | None = None


def qualifies(correct: bool, confidence: str) -> bool:
    if confidence not in ("C", "R", "E", "G"):
        raise ValueError("Invalid confidence")
    return correct and confidence in ("C", "R")


def _reinforce(policy, position, level, failed):
    if policy.max_cycles is not None and failed >= policy.max_cycles:
        return State(Status.DEFERRED, 0, failed)
    return State(Status.REINFORCING, level, failed,
                 position + policy.backoff[level] + 1)


def transition(state: State, correct: bool, confidence: str,
               position: int, policy: Policy = Policy()) -> State:
    """Evaluate one eligible presentation without mutating prior state."""
    if type(position) is not int or position < 1:
        raise ValueError("Position must be positive")
    qualified = qualifies(correct, confidence)
    if state.status == Status.DEFERRED:
        raise ValueError("Deferred question is not eligible")
    if state.status in (Status.UNSEEN, Status.MASTERED):
        if qualified:
            return State(Status.MASTERED, len(policy.backoff), state.failed_cycles)
        return _reinforce(policy, position, 0, state.failed_cycles)
    if state.status != Status.REINFORCING:
        raise ValueError("Invalid mastery status")
    if not 0 <= state.level < len(policy.backoff):
        raise ValueError("Invalid reinforcement level")
    if state.due is not None and position < state.due:
        raise ValueError("Reinforcement is not yet due")
    if not qualified:
        return _reinforce(policy, position, 0, state.failed_cycles + 1)
    level = state.level + 1
    if level == len(policy.backoff):
        return State(Status.MASTERED, level, state.failed_cycles)
    return _reinforce(policy, position, level, state.failed_cycles)


def new_exam(state: State) -> State:
    """Renew cycle budget; prior spacing is local to the old examination.

    Preserve earned progression, but require a new eligible presentation.
    A deferred question restarts at level zero, not as unseen.
    """
    if state.status == Status.DEFERRED:
        return State(Status.REINFORCING)
    return replace(state, failed_cycles=0, due=None)
