import curses
from unittest.mock import Mock

import pytest

from ham_lme import tui
from ham_lme.box_drawing import ASCII
from ham_lme.menu_layout import message_frame
from ham_lme.selector import Item, choose


@pytest.mark.parametrize("size", [(24, 80), (8, 24), (5, 18), (3, 10), (1, 2), (1, 1)])
def test_message_geometry(size):
    h, w = size
    frame, _ = message_frame("Notice", ["a long message "*30], 500, h, w,
                             guidance="Enter", pinned=(("Minutes: 5", "selected"),))
    cells = set()
    for line in frame.lines:
        assert 0 <= line.y < h
        assert 0 <= line.x < w-1
        assert line.x+len(line.text) <= w-1
        for col in range(line.x, line.x+len(line.text)):
            assert (line.y, col) not in cells
            cells.add((line.y, col))
    if w > 1:
        assert any(line.role == "selected" for line in frame.lines)


def test_message_scroll_and_resize():
    messages = [f"Line {i}" for i in range(30)]
    frame, offset = message_frame("Notice", messages, 100, 8, 40, guidance="Back",
                                  glyphs=ASCII)
    assert offset == 25
    assert any("Line 29" in line.text for line in frame.lines)
    assert any(line.text.startswith("+") for line in frame.lines)
    _, larger_offset = message_frame("Notice", messages, offset, 24, 80, guidance="Back")
    assert larger_offset == 9


class Screen:
    encoding = "utf-8"

    def __init__(self, keys, size=(8, 24)):
        self.keys = iter(keys)
        self.size = size
        self.history = []
        self.erase()

    def getmaxyx(self):
        return self.size

    def keypad(self, enabled):
        pass

    def erase(self):
        self.lines = []

    def addnstr(self, y, x, text, length, attr=0):
        self.lines.append(text[:length])

    def refresh(self):
        self.history.append(tuple(self.lines))

    def get_wch(self):
        return next(self.keys)


@pytest.mark.parametrize("key,expected", [("\n", "back"), ("\x1b", None), ("q", None)])
def test_notice_acknowledgement(key, expected):
    screen = Screen([curses.KEY_NPAGE]*12+[key])
    title = "Error: " + "detail "*35 + "final marker"
    assert choose(screen, title, [Item("back", "Back")], searchable=False) == expected
    assert any("Error:" in line for line in screen.history[0])
    assert any("final marker" in line for frame in screen.history for line in frame)


def test_expiration_duration_visible_on_small_screen(monkeypatch):
    screen = Mock()
    screen.getmaxyx.return_value = (4, 24)
    screen.getch.side_effect = [ord("e"), ord("0"), 10, 127, ord("5"), 10]
    monkeypatch.setattr(tui, "expiration_lines", lambda *args: ["result"]*30)
    assert tui.expiration_choice(screen, None, 1, True) == ("extend", 5)
    assert any("Minutes: 5" in str(call) for call in screen.addnstr.call_args_list)
    assert any("finite positive" in str(call) for call in screen.addnstr.call_args_list)


def test_expiration_scroll_preserves_action(monkeypatch):
    screen = Mock()
    screen.getmaxyx.return_value = (8, 40)
    screen.getch.side_effect = [curses.KEY_NPAGE]*10+[ord("u")]
    monkeypatch.setattr(tui, "expiration_lines", lambda *args: ["result"]*30+["last result"])
    assert tui.expiration_choice(screen, None, 1, True) == ("continue", None)
    assert any("last result" in str(call) for call in screen.addnstr.call_args_list)
