import curses

import pytest

from ham_lme import form, menu
from ham_lme.appearance import Appearance
from ham_lme.box_drawing import ASCII
from ham_lme.menu_layout import input_frame


GUIDANCE = ("first", "second")


def assert_bounds(frame, height, width):
    occupied = set()
    for line in frame.lines:
        assert 0 <= line.y < height
        assert 0 <= line.x < width-1
        assert line.x + len(line.text) <= width-1
        cells = {(line.y, col) for col in range(line.x, line.x+len(line.text))}
        assert not occupied & cells
        occupied.update(cells)


@pytest.mark.parametrize("size", [(24, 80), (8, 32), (7, 24), (4, 20), (2, 8), (1, 2), (1, 1)])
def test_form_geometry_and_focus(size):
    rows = [("Name: ", "example"), ("Mode: ", "adaptive"), ("", "[Start] Save Cancel")]
    h, w = size
    frame, offset = input_frame("New", rows, 2, 0, h, w,
                                guidance=GUIDANCE, error="", short_action="[Start]")
    assert_bounds(frame, h, w)
    if w > 1:
        assert any(line.role == "selected" for line in frame.lines)
        assert offset <= 2 < offset+frame.page


def test_input_frame_spacing_and_ascii():
    rows = [("Name: ", "example"), ("", "[Start]")]
    compact, _ = input_frame("New", rows, 0, 0, 24, 80,
                             guidance=GUIDANCE, error="", relaxed=False)
    relaxed, _ = input_frame("New", rows, 0, 0, 24, 80,
                             guidance=GUIDANCE, error="", glyphs=ASCII)
    assert any(line.text.startswith("┌") for line in compact.lines)
    assert any(line.text.startswith("+") for line in relaxed.lines)
    assert len(relaxed.lines) == len(compact.lines)+3


def test_prompt_tail_and_fixed_geometry():
    short, _ = input_frame("Filename", [("", "x_")], 0, 0, 24, 80,
                           guidance=("accept",), tail_index=0)
    long, _ = input_frame("Filename", [("", "x"*200+"end_")], 0, 0, 24, 80,
                          guidance=("accept",), tail_index=0)
    assert [(l.y, l.x, len(l.text)) for l in short.lines] == [
        (l.y, l.x, len(l.text)) for l in long.lines]
    assert any("end_" in l.text and l.role == "selected" for l in long.lines)


def test_form_tail_preserves_label_and_error():
    frame, _ = input_frame("New", [("Name: ", "a"*100+"last"), ("", "[Start]")],
                           0, 0, 12, 40, guidance=GUIDANCE,
                           error="Invalid name", tail_index=0)
    assert any(l.text.startswith("Name: ") and "last" in l.text for l in frame.lines)
    assert any("Invalid name" in l.text and l.role == "title" for l in frame.lines)
    assert_bounds(frame, 12, 40)


class Screen:
    encoding = "utf-8"

    def __init__(self, keys):
        self.keys = iter(keys)
        self.size = (24, 80)
        self.frames = []
        self.erase()

    def getmaxyx(self):
        return self.size

    def keypad(self, enabled):
        pass

    def erase(self):
        self.lines = []

    def addnstr(self, y, x, text, n, attr=0):
        assert 0 <= y < self.size[0]
        assert 0 <= x < self.size[1]-1
        assert x+len(text[:n]) <= self.size[1]-1
        self.lines.append((text[:n], attr))

    def refresh(self):
        self.frames.append(tuple(self.lines))

    def get_wch(self):
        key = next(self.keys)
        if key == curses.KEY_RESIZE:
            self.size = (5, 20)
        return key


@pytest.mark.parametrize("target", ["form", "prompt"])
def test_saved_palette_and_modal_restoration(monkeypatch, target):
    from contextlib import contextmanager
    attrs = {"normal": 10, "title": 20, "selected": 30, "canvas": 40}
    preferences = Appearance(palette="classic", spacing="compact")
    monkeypatch.setattr(form, "menu_appearance", lambda: preferences)

    @contextmanager
    def style(screen, actual):
        assert actual == preferences
        yield attrs

    monkeypatch.setattr(form, "navigation_style", style)
    keys = ["a", "\x11", "n", curses.KEY_RESIZE, "b"]
    if target == "form":
        screen = Screen(keys+["\t", "\n"])
        assert form.edit_form(screen, "Name", [form.Field("name", "Name", "")],
                              lambda v: None) == ("start", {"name": "ab"})
    else:
        screen = Screen(keys+["\n"])
        assert menu.prompt(screen, "Name") == "ab"
    assert any("┌" in text and attr == 20 for text, attr in screen.frames[0])
    assert any("Quit ham-lme?" in text and attr == 20
               for frame in screen.frames for text, attr in frame)
    assert any(attr == 30 for text, attr in screen.frames[-1])


def test_literal_prompt_default_backspace_and_cancel():
    assert menu.prompt(Screen([curses.KEY_BACKSPACE, ":", "q", "\n"]), "Name", "abc") == "ab:q"
    assert menu.prompt(Screen(["x", "\x1b"]), "Name", "abc") is None


def test_long_form_value_is_not_truncated():
    value = "a"*180
    screen = Screen(["z", "\t", "\n"])
    assert form.edit_form(screen, "New", [form.Field("name", "Name", value)],
                          lambda v: None) == ("start", {"name": value+"z"})
