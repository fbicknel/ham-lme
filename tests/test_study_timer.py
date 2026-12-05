import pytest
from ham_lme.study_timer import StudyTimer


def test_budget_boundary():
    timer = StudyTimer(5,100)
    assert not timer.expired(399.99)
    assert timer.expired(400)
    assert timer.label(339.1) == "Study 1:01 | "


def test_pause_exclusion():
    timer = StudyTimer(1,0)
    timer.exclude(30)
    assert not timer.expired(60)
    assert timer.expired(90)


def test_unlimited():
    timer = StudyTimer(None,0)
    timer.exclude(100)
    assert not timer.expired(10000)
    assert timer.label(0) == ""


def test_invalid():
    for minutes in (0,-1,float("nan"),float("inf")):
        with pytest.raises(ValueError):
            StudyTimer(minutes,0)
