from datetime import datetime, timedelta, timezone

import pytest

from ham_lme.retention import Evidence
from ham_lme.retention_state import reconstruct


START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def event(day, correct=True, status="mastered", confidence="C"):
    return Evidence(1, 1, START + timedelta(days=day), correct,
                    confidence, 5, "normal", status, None)


def test_requires_explicit_initial_mastery():
    assert reconstruct([]) is None
    assert reconstruct([event(0, status=None)]) is None
    assert reconstruct([event(0, confidence="G")]) is None
    assert reconstruct([event(0)]).due_at == START + timedelta(days=2)


def test_early_success_does_not_postpone():
    assert reconstruct([event(0), event(1)]) == reconstruct([event(0)])


def test_overdue_conventional_success():
    state = reconstruct([event(0), event(30, status=None)])
    assert state.interval_days == 30
    assert state.due_at == START + timedelta(days=60)


def test_same_day_recovery_restores_deadline():
    initial = reconstruct([event(0), event(2)])
    state = reconstruct([event(0), event(2), event(3, False, "reinforcing"),
                         event(3.5, status="reinforcing"), event(4)])
    assert state == initial


def test_failure_penalties_and_late_reacquisition():
    events = [event(0), event(2), event(3, False, "reinforcing"),
              event(4, False, "reinforcing")]
    state = reconstruct(events)
    assert state.consecutive_failures == 2
    assert state.interval_days == pytest.approx(4 * .8 * .64)
    recovered = reconstruct(events + [event(5)])
    assert recovered.consecutive_failures == 0
    assert recovered.anchor == START + timedelta(days=5)
    assert recovered.interval_days == state.interval_days
    again = reconstruct(events + [event(5), event(6, False, "reinforcing")])
    assert again.consecutive_failures == 1
    assert again.interval_days == pytest.approx(recovered.interval_days * .8)


def test_guess_does_not_restore_mastery():
    events = [event(0), event(1, False, "reinforcing")]
    state = reconstruct(events + [event(1.5, confidence="G", status=None)])
    assert state.consecutive_failures == 2


def test_clock_regression_does_not_move_anchor_backwards():
    state = reconstruct([event(2), event(1), event(4)])
    assert state.anchor == START + timedelta(days=4)
    assert state.interval_days == 4


def test_retention_at_deadline():
    state = reconstruct([event(0)])
    assert not state.due(START)
    assert state.due(state.due_at)
    assert state.estimated_retention(state.due_at) == pytest.approx(.8)
