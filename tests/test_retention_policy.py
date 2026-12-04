import pytest

from ham_lme.retention_policy import RetentionPolicy


def test_decay_and_due_boundary():
    p = RetentionPolicy()
    assert p.retention(2, 0) == 1
    assert p.retention(2, 2) == pytest.approx(.8)
    assert p.retention(2, p.half_life(2)) == pytest.approx(.5)
    assert not p.due(2, 1.999)
    assert p.due(2, 2)
    assert p.due(2, 3)


def test_success_progression_and_cap():
    p = RetentionPolicy()
    interval = p.initial_review_interval_days
    for expected in (4, 8, 16, 30, 30):
        interval = p.successful_interval(interval, interval)
        assert interval == expected


def test_early_and_overdue_success():
    p = RetentionPolicy()
    assert p.successful_interval(4, 3) == 4
    assert p.successful_interval(.25, .99) == .25
    assert p.successful_interval(.25, 1) == 2
    assert p.successful_interval(4, 10) == 20
    assert p.successful_interval(4, 30) == 30


def test_graduated_failure_and_floor():
    p = RetentionPolicy()
    interval = p.failed_interval(30, 1)
    assert interval == pytest.approx(24)
    interval = p.failed_interval(interval, 2)
    assert interval == pytest.approx(15.36)
    assert p.failed_interval(interval, 3) == pytest.approx(7.86432)
    assert p.failed_interval(.25, 1) == .25


@pytest.mark.parametrize("kwargs", [
    {"initial_review_interval_days": 0},
    {"max_review_interval_days": 1},
    {"min_review_interval_days": -1},
    {"min_positive_interval_days": .5},
    {"recovery_window_days": -1},
    {"success_multiplier": 1},
    {"failure_penalty_base": 1},
    {"review_threshold": 0},
    {"review_threshold": 1},
    {"review_threshold": float("nan")},
    {"success_multiplier": True},
])
def test_invalid_policy(kwargs):
    with pytest.raises(ValueError):
        RetentionPolicy(**kwargs)


def test_invalid_inputs():
    p = RetentionPolicy()
    with pytest.raises(ValueError):
        p.retention(2, -1)
    with pytest.raises(ValueError):
        p.due(0, 2)
    with pytest.raises(ValueError):
        p.failed_interval(2, 0)


def test_threshold_does_not_change_due_date():
    p = RetentionPolicy(review_threshold=.9)
    assert p.retention(2, 2) == pytest.approx(.9)
    assert p.due(2, 2)
