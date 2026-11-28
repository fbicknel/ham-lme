import pytest
from ham_lme.mastery import Policy, State, Status, transition, new_exam


@pytest.mark.parametrize("correct", [True, False])
@pytest.mark.parametrize("confidence", list("CREG"))
def test_first_exposure(correct, confidence):
    state = transition(State(), correct, confidence, 1)
    if correct and confidence in "CR":
        assert state == State(Status.MASTERED, 4)
    else:
        assert state == State(Status.REINFORCING, 0, 0, 3)


def test_backoff():
    state = transition(State(), False, "C", 1)
    for level, position, due in [(1, 3, 6), (2, 6, 11), (3, 11, 20)]:
        with pytest.raises(ValueError, match="not yet due"):
            transition(state, True, "R", position - 1)
        state = transition(state, True, "R", position)
        assert state == State(Status.REINFORCING, level, 0, due)
    assert transition(state, True, "C", 20) == State(Status.MASTERED, 4)


def test_cycle_exhaustion():
    state = transition(State(), False, "C", 1)
    state = transition(state, True, "C", 3)
    state = transition(state, True, "E", 6)
    assert state == State(Status.REINFORCING, 0, 1, 8)
    state = transition(state, False, "R", 8)
    assert state == State(Status.DEFERRED, 0, 2)
    with pytest.raises(ValueError, match="Deferred"):
        transition(state, True, "C", 10)
    assert new_exam(state) == State(Status.REINFORCING)


def test_unlimited():
    policy = Policy(max_cycles=None)
    state = transition(State(), False, "G", 1, policy)
    for position in (3, 5, 7, 9):
        state = transition(state, False, "G", position, policy)
    assert state == State(Status.REINFORCING, 0, 4, 11)


@pytest.mark.parametrize("correct,confidence", [(False, "C"), (True, "E"), (True, "G")])
def test_regression(correct, confidence):
    state = State(Status.MASTERED, 4, 1)
    assert transition(state, True, "R", 1) == state
    assert transition(state, correct, confidence, 1) == State(Status.REINFORCING, 0, 1, 3)


def test_new_exam_preserves_progress():
    state = new_exam(State(Status.REINFORCING, 2, 1, 20))
    assert state == State(Status.REINFORCING, 2)
    assert transition(state, True, "R", 1) == State(Status.REINFORCING, 3, 0, 10)


def test_custom_policy():
    policy = Policy((2,), 1)
    state = transition(State(), False, "C", 1, policy)
    assert state.due == 4
    assert transition(state, True, "R", 4, policy) == State(Status.MASTERED, 1)


@pytest.mark.parametrize("backoff,limit", [((), 2), ((0,), 2), ((True,), 2), ((1,), 0), ((1,), True)])
def test_invalid_policy(backoff, limit):
    with pytest.raises(ValueError):
        Policy(backoff, limit)
