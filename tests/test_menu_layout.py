import curses

import pytest

from ham_lme.menu_layout import navigation_frame
from ham_lme.appearance import Appearance
from ham_lme.selector import Item, Selection, choose


ITEMS = [
    Item("new", "New examination", "Create a new examination"),
    Item("resume", "Resume examination", "Continue an unfinished examination"),
    Item("disabled", "Disabled action", "Not available", False),
    Item("quit", "Quit", "Exit"),
]


def test_centered_relaxed_frame():
    state = Selection(ITEMS)
    frame = navigation_frame(state, "Main Menu", 25, 80)
    selected = next(line for line in frame.lines if line.role == "selected")
    resume = next(line for line in frame.lines if "Resume examination" in line.text)
    top = frame.lines[0]
    assert top.text.startswith("┌") and top.text.endswith("┐")
    assert "Main Menu" in top.text
    assert abs(top.x - (79 - len(top.text) - top.x)) <= 1
    assert resume.y - selected.y == 2
    assert any("Create a new examination" in line.text for line in frame.lines)
    assert not any("Continue an unfinished examination" in line.text for line in frame.lines)
    assert any(line.role == "disabled" for line in frame.lines)


@pytest.mark.parametrize("height,width", [(25, 80), (12, 40), (7, 13), (6, 10), (3, 8), (2, 4), (1, 2), (0, 0)])
def test_geometry_bounds(height, width):
    state = Selection(ITEMS)
    state.move(100)
    frame = navigation_frame(state, "A very long title for a small screen", height, width)
    assert frame.page >= 1
    for line in frame.lines:
        assert 0 <= line.y < height
        assert 0 <= line.x < width - 1
        assert line.x + len(line.text) <= width - 1
    if height > 0 and width > 1:
        assert any(line.role == "selected" for line in frame.lines)


def test_compact_scroll_and_resize():
    state = Selection([Item(str(i), f"Choice {i}") for i in range(11)])
    frame = navigation_frame(state, "Main Menu", 12, 40)
    assert frame.page < 11
    state.move(100)
    frame = navigation_frame(state, "Main Menu", 12, 40)
    assert "Choice 10" in next(line.text for line in frame.lines if line.role == "selected")
    assert any("11/11" in line.text for line in frame.lines)
    frame = navigation_frame(state, "Main Menu", 40, 80)
    assert state.current.key == "10"
    assert state.offset == 0
    assert frame.page >= 11


def test_explicit_compact_spacing():
    frame = navigation_frame(Selection(ITEMS), "Main Menu", 25, 80, relaxed=False)
    selected = next(line for line in frame.lines if line.role == "selected")
    resume = next(line for line in frame.lines if "Resume examination" in line.text)
    assert resume.y - selected.y == 1


def test_empty_frame():
    frame = navigation_frame(Selection([]), "Empty", 25, 80)
    assert any("No items" in line.text for line in frame.lines)


class Screen:
    def __init__(self, keys):
        self.keys = iter(keys)
        self.frames = []
        self.size = (25, 80)

    def get_wch(self):
        key = next(self.keys)
        if key == curses.KEY_RESIZE:
            self.size = (8, 30)
        return key

    def getmaxyx(self):
        return self.size

    def keypad(self, value):
        pass

    def erase(self):
        self.frames.append([])

    def addnstr(self, y, x, text, length, attr):
        assert 0 <= y < self.size[0]
        assert x + len(text[:length]) <= self.size[1] - 1
        self.frames[-1].append((y, x, text, attr))

    def refresh(self):
        pass


def test_navigation_renderer_keyboard_and_resize():
    screen = Screen(["/", curses.KEY_DOWN, curses.KEY_RESIZE, "\n"])
    assert choose(screen, "Main Menu", ITEMS, navigation=True, appearance=Appearance()) == "resume"
    assert all(not any("Search:" in row[2] for row in frame) for frame in screen.frames)
    assert any("Main Menu" in row[2] for row in screen.frames[0])
    assert any(row[3] == curses.A_REVERSE and "Resume examination" in row[2]
               for row in screen.frames[-1])


def test_data_selector_unchanged():
    screen = Screen(["/", "r", "e", "s", "u", "m", "e", "\n", "\n"])
    assert choose(screen, "Examinations", ITEMS) == "resume"
    assert any("Search:" in row[2] for row in screen.frames[0])


@pytest.mark.parametrize("kwargs,items", [
    ({"multiple": True}, ITEMS),
    ({}, [Item("g", "Group"), Item("a", "Alpha", parent="g")]),
])
def test_navigation_rejects_data_selector_features(kwargs, items):
    with pytest.raises(ValueError):
        choose(Screen([]), "Menu", items, navigation=True, appearance=Appearance(), **kwargs)
