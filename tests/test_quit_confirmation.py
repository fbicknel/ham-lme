import curses
from types import SimpleNamespace

import pytest

from ham_lme import tui
from ham_lme.learn_o_meter import MeterCounts


@pytest.mark.parametrize("keys, expected", [
    ("qy", None), ("qd", "discarded"), ("QD", "discarded"),
    ("qnqy", None), ("QNqy", None), ("q\x1bqy", None),
    (":q\nnqy", None), (":quit\n\nqy", None),
    (":q\ny", "discarded"), (":quit\nY", "discarded"),
    (":q!\n", "discarded"), (":quit!\n", "discarded"),
    ("ZZ", None), ("ZQy", "discarded"), ("ZQnZZ", None),
    ("\x11y", "application"), ("\x11\nZZ", None),
    (":w\n:quit\n", None), (":w!\n:q!\n", None),
    (":wq\n", None), (":wq!\n", None), (":w!q\n", None),
    (":export\n:q!\n", "discarded"),
])
def test_quit_confirmation(monkeypatch, keys, expected):
    exports = []
    # Supply the new evidence reader alongside the other simulated session reads.
    meter = SimpleNamespace(read=lambda answered: MeterCounts(0, 0, 0, 1))
    monkeypatch.setattr(tui, "LearningMeter", lambda path, sid: meter)
    monkeypatch.setattr(tui, "session_checkpoint", lambda *args: (0, 1))
    monkeypatch.setattr(tui, "export_session", lambda *args: exports.append(args))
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
    assert list(inputs) == []
    assert exports == ([("test.db", 8)] if keys.startswith(":export") else [])
    assert calls == []  # UI returns intent; wrapper owns persistence.

def test_narrow_exit_requires_visible_intent():
    keys = iter([ord("d"), 27])
    screen = SimpleNamespace(getch=lambda: next(keys), getmaxyx=lambda: (1, 5),
                             refresh=lambda: None, addstr=lambda *args: None,
                             addnstr=lambda *args: None)
    assert tui.exit_dialog(screen, "menu", True) is False


@pytest.mark.parametrize("mode,label", [
    ("application", "[N] Cancel"), ("discard", "[N] Cancel"), ("menu", "[Esc] Cancel"),
])
def test_exit_highlights_only_cancel_after_resize(mode, label):
    sizes = iter([(3, 24), (24, 80)])
    keys = iter([curses.KEY_RESIZE, 10])
    writes = []
    screen = SimpleNamespace(
        getmaxyx=lambda: next(sizes), getch=lambda: next(keys),
        refresh=lambda: None, addnstr=lambda *args: writes.append(args),
    )
    assert tui.exit_dialog(screen, mode, False) is False
    assert [s for _, _, s, _, attr in writes if attr & curses.A_REVERSE] == [
        "Esc cancel", label,
    ]
    (y, x), = [(row, col) for row, col, s, _, attr in writes
               if s == label and attr & curses.A_REVERSE]
    assert any(row == y and col + s.index(label) == x
               for row, col, s, _, attr in writes if label in s and attr == curses.A_NORMAL)


@pytest.mark.parametrize("mode,keys,label,result", [
    ("menu", [curses.KEY_LEFT, 10], "[D] Discard", "discarded"),
    ("menu", [curses.KEY_RIGHT, 13], "[Y] Save", "save"),
    ("menu", [curses.KEY_LEFT, curses.KEY_RIGHT, 10], "[Esc] Cancel", False),
    ("application", [curses.KEY_LEFT, curses.KEY_ENTER], "[Y] Quit", "application"),
    ("discard", [curses.KEY_RIGHT, 10], "[Y] Discard", "discarded"),
    ("discard", [curses.KEY_LEFT, 27], "[Y] Discard", False),
])
def test_exit_arrow_selection(mode, keys, label, result):
    inputs = iter(keys)
    writes = []
    screen = SimpleNamespace(
        getmaxyx=lambda: (24, 80), getch=lambda: next(inputs),
        refresh=lambda: None, addnstr=lambda *args: writes.append(args),
    )
    assert tui.exit_dialog(screen, mode, True) == result
    highlighted = [s for _, _, s, _, attr in writes if attr & curses.A_REVERSE]
    assert highlighted[0].endswith("Cancel")
    assert highlighted[-1] == label


def test_compact_resize_clears_discard_selection():
    sizes = iter([(24, 80), (24, 80), (8, 30), (24, 80)])
    keys = iter([curses.KEY_LEFT, curses.KEY_RESIZE, curses.KEY_RESIZE, 10])
    screen = SimpleNamespace(
        getmaxyx=lambda: next(sizes), getch=lambda: next(keys),
        refresh=lambda: None, addnstr=lambda *args: None,
    )
    assert tui.exit_dialog(screen, "menu", True) is False
