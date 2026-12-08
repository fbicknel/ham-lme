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


@pytest.mark.parametrize("key,expected", [(ord("u"), ("continue", None)), (27, (None, None)), (ord("q"), (None, None))])
def test_expiration_choice(monkeypatch, key, expected):
    from unittest.mock import Mock
    from ham_lme import tui
    screen = Mock()
    screen.getmaxyx.return_value = (24, 80)
    screen.getch.return_value = key
    monkeypatch.setattr(tui, "expiration_lines", lambda *args: ["TIME EXPIRED"])
    assert tui.expiration_choice(screen, None, 1, True) == expected


@pytest.mark.parametrize("key,action", [(ord("e"), "extend"), (ord("r"), "retake")])
def test_expiration_duration(monkeypatch, key, action):
    from unittest.mock import Mock
    from ham_lme import tui
    screen = Mock()
    screen.getmaxyx.return_value = (24, 80)
    screen.getch.side_effect = [key, ord("0"), 10, 127, ord("5"), 10]
    monkeypatch.setattr(tui, "expiration_lines", lambda *args: ["TIME EXPIRED"])
    assert tui.expiration_choice(screen, None, 1, False) == (action, 5)


def test_expiration_restart_label(monkeypatch):
    from ham_lme import tui
    monkeypatch.setattr(tui, "session_status", lambda *args: {"answered": 2, "total": 5})
    monkeypatch.setattr(tui, "session_statistics", lambda *args: {})
    monkeypatch.setattr(tui, "score_lines", lambda stats: [])
    lines = tui.expiration_lines("test.db", 42, True)
    assert "E: extend | U: continue untimed | R: restart timed exam" in lines
    assert "Examination #42 retained" in lines
    assert "Resume examination > #42" in lines
