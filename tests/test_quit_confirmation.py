import curses
from types import SimpleNamespace

import pytest

from ham_lme import tui


@pytest.mark.parametrize("keys, expected, discarded", [
    ("qy", None, False),
    ("qd", "discarded", True),
    ("QD", "discarded", True),
    ("qn", "discarded", True),
    ("QN", "discarded", True),
    ("q\x1bqy", None, False),
    (":q\nn", "discarded", True),
    (":quit!\n", "discarded", True),
])
def test_quit_confirmation(monkeypatch, keys, expected, discarded):
    inputs = iter(map(ord, keys))
    screen = SimpleNamespace(
        getch=lambda: next(inputs),
        getmaxyx=lambda: (40, 160),
    )
    for name in ("keypad", "erase", "addch", "addstr", "addnstr", "move", "refresh"):
        setattr(screen, name, lambda *args: None)
    monkeypatch.setattr(curses, "has_colors", lambda: False)
    monkeypatch.setattr(curses, "ACS_VLINE", ord("|"), raising=False)
    question = SimpleNamespace(wording="Question", choices=[
        ("A", "One"), ("B", "Two"), ("C", "Three"), ("D", "Four")
    ], figure=None)
    monkeypatch.setattr(tui, "next_question", lambda *args: (1, question))
    monkeypatch.setattr(tui, "session_status", lambda *args: {"answered": 0, "total": 1})
    monkeypatch.setattr(tui, "load_attempts", lambda *args: [])
    monkeypatch.setattr(tui, "mastery_report", lambda *args: None)
    monkeypatch.setattr(tui, "session_statistics", lambda *args: {
        "overall": {"correct": 0, "total": 0, "mastered": 0}, "classes": {}
    })
    calls = []
    monkeypatch.setattr(tui, "discard_session", lambda *args: calls.append(args))
    assert tui._run(screen, "test.db", 8) == expected
    assert calls == []  # UI returns intent; wrapper owns persistence.
