import pytest

from ham_lme.box_drawing import ASCII, UNICODE, box_glyphs
from ham_lme.menu_layout import navigation_frame, adjacent_frame
from ham_lme.selector import Item, Selection, choose
from ham_lme.appearance import Appearance
from ham_lme.menu_commands import draw_quit_dialog


class Screen:
    def __init__(self, encoding, keys=()):
        self.encoding = encoding
        self.keys = iter(keys)
        self.lines = []

    def getmaxyx(self):
        return 24, 100

    def addnstr(self, y, x, text, n, attr=0):
        text[:n].encode(self.encoding)
        self.lines.append(text[:n])

    def erase(self):
        self.lines.clear()

    def keypad(self, enabled):
        pass

    def refresh(self):
        pass

    def get_wch(self):
        return next(self.keys)


@pytest.mark.parametrize("encoding,expected", [("utf-8", UNICODE), ("ascii", ASCII), ("latin-1", ASCII)])
def test_encoding_selection(encoding, expected):
    assert box_glyphs(Screen(encoding)) == expected


@pytest.mark.parametrize("glyphs", [UNICODE, ASCII])
def test_frame_corners_and_separator(glyphs):
    frame = navigation_frame(Selection([Item("x", "Choice")]), "Menu", 24, 80, glyphs=glyphs)
    borders = [line.text for line in frame.lines if line.role == "title"]
    assert borders[0].startswith(glyphs.tl) and borders[0].endswith(glyphs.tr)
    assert borders[1].startswith(glyphs.right_branch) and borders[1].endswith(glyphs.left_branch)
    assert borders[2].startswith(glyphs.bl) and borders[2].endswith(glyphs.br)


@pytest.mark.parametrize("glyphs", [UNICODE, ASCII])
def test_connected_cascade(glyphs):
    frame = adjacent_frame(Selection([Item("child", "Child >")]), "Parent",
                           Selection([Item("leaf", "Leaf")]), "Child",
                           24, 100, glyphs=glyphs)
    connector = next(line for line in frame.lines if line.text == glyphs.horizontal * 4)
    parent = next(line for line in frame.lines if line.y == connector.y
                  and line.x + len(line.text) == connector.x)
    child = next(line for line in frame.lines if line.y == connector.y
                 and line.x == connector.x + 4)
    assert parent.text.endswith(glyphs.right_branch)
    assert child.text.startswith(glyphs.top_branch)


@pytest.mark.parametrize("encoding,glyphs", [("utf-8", UNICODE), ("ascii", ASCII)])
def test_menu_and_quit_use_same_glyphs(encoding, glyphs):
    screen = Screen(encoding, ["\x11", "n", "\n"])
    assert choose(screen, "Menu", [Item("x", "Choice")], navigation=True,
                  appearance=Appearance()) == "x"
    assert any(line.startswith(glyphs.tl) and line.endswith(glyphs.tr) for line in screen.lines)
    draw_quit_dialog(screen, False)
    assert any(line == glyphs.tl + glyphs.horizontal * 50 + glyphs.tr for line in screen.lines)


@pytest.mark.parametrize("encoding", [None, "", 123])
def test_missing_or_nonstring_encoding_uses_locale(monkeypatch, encoding):
    from ham_lme import box_drawing
    monkeypatch.setattr(box_drawing.locale, "getpreferredencoding", lambda _: "utf-8")
    assert box_glyphs(Screen(encoding)) == UNICODE


def test_mock_screen_encoding_uses_locale(monkeypatch):
    from unittest.mock import Mock
    from ham_lme import box_drawing
    monkeypatch.setattr(box_drawing.locale, "getpreferredencoding", lambda _: "ascii")
    assert box_glyphs(Mock()) == ASCII


def test_unknown_codec_falls_back():
    assert box_glyphs(Screen("not-a-real-codec")) == ASCII
