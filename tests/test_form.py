import curses
from ham_lme.form import Field, edit_form


class Screen:
    def __init__(self, keys, size=(24, 80)):
        self.keys = iter(keys)
        self.size = size
        self.lines = []
    def keypad(self, value): pass
    def getmaxyx(self): return self.size
    def erase(self): self.lines = []
    def addnstr(self, y, x, text, n, attr):
        assert 0 <= y < self.size[0]
        self.lines.append(text[:n])
    def refresh(self): pass
    def get_wch(self): return next(self.keys)


def test_form_edit_and_save():
    fields = [Field("name", "Name", ""), Field("mode", "Mode", "a", ("a", "b")),
              Field("enabled", "Enabled", True)]
    screen = Screen(["X", "\t", curses.KEY_RIGHT, "\t", " ", "\t", curses.KEY_RIGHT, "\n"])
    assert edit_form(screen, "New", fields, lambda v: None) == (
        "save", dict(name="X", mode="b", enabled=False))
    assert any("Name: X" in line for line in screen.lines)


def test_form_validation_retains_values():
    fields = [Field("count", "Count", "0")]
    screen = Screen(["\t", "\n", curses.KEY_BTAB, "\x15", "5", "\n", "\n"], (6, 40))
    assert edit_form(screen, "New", fields, lambda v: "Invalid" if v["count"] == "0" else None) == ("start", {"count": "5"})


def test_form_cancel():
    assert edit_form(Screen(["\x1b"]), "New", [Field("x", "X", "")], lambda v: None) is None
    assert edit_form(Screen(["\t", curses.KEY_LEFT, "\n"]), "New", [Field("x", "X", "")], lambda v: None) is None
