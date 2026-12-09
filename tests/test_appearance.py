import curses
from dataclasses import replace

import pytest

from ham_lme import appearance, appearance_menu, menu
from ham_lme.appearance import Appearance, load_appearance, save_appearance
from ham_lme.selector import Item, choose


def test_defaults_and_persistence(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    target = tmp_path / "ham-lme"
    target.mkdir()
    learner = target / "config.yaml"
    original = b"# Personal learner policy\nshow_active_mastery: true\n"
    learner.write_bytes(original)
    assert load_appearance() == Appearance()
    preferences = Appearance("classic", "compact")
    save_appearance(preferences)
    assert load_appearance() == preferences
    assert appearance.appearance_path() == target / "appearance.yaml"
    assert learner.read_bytes() == original
    assert not list(target.glob(".appearance-*"))


@pytest.mark.parametrize("data", [
    "palette: nonexistent", "spacing: false", "palette: []", "unknown: 1", "[1, 2]", "palette: [",
])
def test_invalid_appearance(tmp_path, data):
    path = tmp_path / "appearance.yaml"
    path.write_text(data)
    with pytest.raises(ValueError):
        load_appearance(path)


def test_failed_replace_preserves_preferences(tmp_path, monkeypatch):
    path = tmp_path / "appearance.yaml"
    save_appearance(Appearance("classic"), path)
    original = path.read_bytes()

    def fail(*args):
        raise OSError("replace failed")

    monkeypatch.setattr(appearance.os, "replace", fail)
    with pytest.raises(OSError, match="replace failed"):
        save_appearance(Appearance("midnight"), path)
    assert path.read_bytes() == original
    assert not list(tmp_path.glob(".appearance-*"))


def test_invalid_file_falls_back_without_overwriting(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    path = appearance.appearance_path()
    path.parent.mkdir()
    path.write_text("palette: invalid")
    assert appearance.menu_appearance() == Appearance()
    with pytest.raises(ValueError):
        appearance_menu.edit_appearance(None)
    assert path.read_text() == "palette: invalid"


@pytest.mark.parametrize("finish", ["save", "cancel", None])
def test_settings_preview_and_save_cancel(monkeypatch, finish):
    steps = iter([
        ("Settings | Appearance", "palette", Appearance(), None),
        ("Color palette", "classic", Appearance(), "terminal"),
        ("Settings | Appearance", "spacing", Appearance("classic"), "palette"),
        ("Menu spacing", "compact", Appearance("classic"), "relaxed"),
        ("Settings | Appearance", "preview", Appearance("classic", "compact"), "spacing"),
        ("Preview | Enter/Esc return", None, Appearance("classic", "compact"), None),
        ("Settings | Appearance", finish, Appearance("classic", "compact"), "preview"),
    ])
    def select(screen, title, items, **kwargs):
        expected_title, action, draft, initial = next(steps)
        assert title == expected_title
        assert kwargs["navigation"]
        assert kwargs["appearance"] == draft
        assert kwargs.get("initial_key") == initial
        assert action is None or action in [i.key for i in items]
        return action
    saved = []
    monkeypatch.setattr(appearance_menu, "load_appearance", Appearance)
    monkeypatch.setattr(appearance_menu, "choose", select)
    monkeypatch.setattr(appearance_menu, "save_appearance", saved.append)
    assert appearance_menu.edit_appearance(None) is None
    assert saved == ([Appearance("classic", "compact")] if finish == "save" else [])
    assert next(steps, None) is None


def test_settings_dispatch(monkeypatch):
    calls = []
    monkeypatch.setattr(menu, "edit_appearance", lambda screen, **kwargs: calls.append((screen, kwargs["ancestors"])))
    assert menu.execute_action("screen", "db", "settings") is None
    assert calls[0][0] == "screen"
    assert calls[0][1][0].title == "ham-lme | Main Menu"
    assert calls[0][1][0].initial_key == "settings"


def color_terminal(monkeypatch, colors=8, pairs=16):
    calls = []
    monkeypatch.setattr(curses, "has_colors", lambda: True)
    monkeypatch.setattr(curses, "start_color", lambda: None)
    monkeypatch.setattr(curses, "COLORS", colors, raising=False)
    monkeypatch.setattr(curses, "COLOR_PAIRS", pairs, raising=False)
    monkeypatch.setattr(curses, "init_pair", lambda *a: calls.append(a))
    monkeypatch.setattr(curses, "color_pair", lambda n: n << 8)
    return calls


@pytest.mark.parametrize("palette", ["classic", "contemporary", "midnight"])
@pytest.mark.parametrize("colors", [8, 256])
def test_palette_pairs(monkeypatch, palette, colors):
    calls = color_terminal(monkeypatch, colors)
    attrs, background = appearance.palette_attributes(Appearance(palette))
    assert len(calls) == 4
    assert calls[3] == (4, curses.COLOR_WHITE, curses.COLOR_BLACK)
    assert all(0 <= c < colors for _, fg, bg in calls for c in (fg, bg))
    assert attrs["normal"] == 1 << 8
    assert background == attrs["canvas"] == 4 << 8
    assert attrs["selected"] != attrs["normal"]
    if palette == "classic":
        yellow, blue = (227, 18) if colors >= 256 else (curses.COLOR_YELLOW, curses.COLOR_BLUE)
        assert calls[0] == (1, yellow, blue)
        assert calls[1] == (2, yellow, blue)
        assert calls[2] == (3, blue, yellow)


@pytest.mark.parametrize("palette", ["terminal", "monochrome"])
def test_terminal_attributes_without_color_initialization(monkeypatch, palette):
    monkeypatch.setattr(curses, "has_colors", lambda: pytest.fail("checked color support"))
    attrs, background = appearance.palette_attributes(Appearance(palette))
    assert background is None
    assert attrs["selected"] == curses.A_REVERSE


@pytest.mark.parametrize("colors,pairs", [(0, 16), (8, 2), (8, 4)])
def test_insufficient_color_capacity(monkeypatch, colors, pairs):
    calls = color_terminal(monkeypatch, colors, pairs)
    attrs, background = appearance.palette_attributes(Appearance("classic"))
    assert calls == []
    assert background is None
    assert attrs["selected"] == curses.A_REVERSE


def test_color_initialization_failure(monkeypatch):
    color_terminal(monkeypatch)
    def fail(*args):
        raise curses.error("unsupported")
    monkeypatch.setattr(curses, "init_pair", fail)
    attrs, background = appearance.palette_attributes(Appearance("classic"))
    assert background is None
    assert attrs["selected"] == curses.A_REVERSE


class Screen:
    def __init__(self, keys):
        self.keys = iter(keys)
        self.backgrounds = []
        self.lines = []

    def getmaxyx(self):
        return 25, 80

    def get_wch(self):
        return next(self.keys)

    def getbkgd(self):
        return 32

    def bkgdset(self, *args):
        self.backgrounds.append(args)

    def keypad(self, value):
        pass

    def erase(self):
        self.lines.clear()

    def addnstr(self, y, x, text, length, attr):
        self.lines.append((y, text, attr))

    def refresh(self):
        pass


@pytest.mark.parametrize("spacing,delta", [("compact", 1), ("relaxed", 2)])
def test_navigation_preview_uses_palette_and_spacing(monkeypatch, spacing, delta):
    color_terminal(monkeypatch)
    screen = Screen(["\n"])
    items = [Item("a", "Alpha"), Item("b", "Beta")]
    assert choose(screen, "Menu", items, navigation=True,
                  appearance=Appearance("classic", spacing)) == "a"
    first = next(line for line in screen.lines if "Alpha" in line[1])
    second = next(line for line in screen.lines if "Beta" in line[1])
    assert second[0] - first[0] == delta
    assert first[2] == (3 << 8) | curses.A_BOLD
    assert screen.backgrounds == [(" ", 4 << 8), (32,)]


def test_background_restored_on_error(monkeypatch):
    color_terminal(monkeypatch)
    screen = Screen([])
    with pytest.raises(StopIteration):
        choose(screen, "Menu", [Item("a", "Alpha")], navigation=True,
               appearance=Appearance("classic"))
    assert screen.backgrounds[-1] == (32,)


@pytest.mark.parametrize("palette", ["classic", "contemporary", "midnight"])
def test_panel_color_is_localized(monkeypatch, palette):
    calls = color_terminal(monkeypatch)
    class Canvas(Screen):
        def __init__(self):
            super().__init__(["\n"])
            self.size = (25, 100)
            self.bg = 32
            self.cells = []
        def getmaxyx(self):
            return self.size
        def bkgdset(self, *args):
            super().bkgdset(*args)
            self.bg = args[-1]
        def erase(self):
            h, w = self.size
            self.cells = [[self.bg for _ in range(w)] for _ in range(h)]
        def addnstr(self, y, x, text, length, attr):
            for col in range(x, x + min(len(text), length)):
                self.cells[y][col] = attr

    screen = Canvas()
    items = [Item("a", "Alpha"), Item("b", "Beta", "Context")]
    assert choose(screen, "Menu", items, navigation=True,
                  appearance=Appearance(palette)) == "a"
    canvas_pair = 4 << 8
    panel_pair = 1 << 8
    pair = lambda attr: attr & 0xff00
    h, w = screen.size
    assert all(pair(screen.cells[y][0]) == canvas_pair for y in range(h))
    assert all(pair(screen.cells[y][w-1]) == canvas_pair for y in range(h))
    assert all(pair(cell) == canvas_pair for cell in screen.cells[0])
    assert all(pair(cell) == canvas_pair for cell in screen.cells[-1])
    assert any(pair(cell) == panel_pair for row in screen.cells for cell in row)
    assert any(pair(cell) == 3 << 8 for row in screen.cells for cell in row)
    assert calls[-1] == (4, curses.COLOR_WHITE, curses.COLOR_BLACK)
    assert screen.bg == 32
