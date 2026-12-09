import curses

import pytest

from ham_lme import appearance_menu, menu
from ham_lme.appearance import Appearance, load_appearance, save_appearance
from ham_lme.menu_layout import adjacent_frame
from ham_lme.menu_navigation import MenuNavigation
from ham_lme.selector import Item, MenuPanel, Selection, choose


LEFT = (Item("new", "New examination >", "Create an examination"),
        Item("resume", "Resume examination"),
        Item("quit", "Quit"))
RIGHT = (Item("configure", "Configure examination"), Item("subset", "Start fixed subset"),
         Item("back", "Back"))


@pytest.mark.parametrize("active", ["left", "right"])
@pytest.mark.parametrize("width", [76, 120])
def test_adjacent_geometry(active, width):
    frame = adjacent_frame(Selection(LEFT), "Main Menu",
                           Selection(RIGHT, initial_key="subset"), "New examination",
                           25, width, active=active)
    assert frame is not None
    assert any("Main Menu" in line.text for line in frame.lines)
    assert any("Configure examination" in line.text for line in frame.lines)
    selected = [line for line in frame.lines if line.role == "selected"]
    assert len(selected) == 1
    assert ("New examination" if active == "left" else "Start fixed subset") in selected[0].text
    cells = set()
    for line in frame.lines:
        assert 0 <= line.y < 25
        assert 0 <= line.x < width - 1
        assert line.x + len(line.text) <= width - 1
        for col in range(line.x, line.x + len(line.text)):
            assert (line.y, col) not in cells
            cells.add((line.y, col))
    assert sum(line.y == 24 for line in frame.lines) == 1
    assert any("Up/Down move" in line.text for line in frame.lines)


@pytest.mark.parametrize("height,width", [(25, 60), (6, 120), (2, 4)])
def test_adjacent_falls_back(height, width):
    assert adjacent_frame(Selection(LEFT), "Main Menu", Selection(RIGHT),
                          "New examination", height, width) is None


def test_adjacent_compact_and_scroll():
    left = Selection([Item(str(i), f"Item {i}") for i in range(30)])
    left.move(100)
    frame = adjacent_frame(left, "Parent", Selection(RIGHT), "Child", 9, 100)
    assert frame.page < 30
    assert any("Item 29" in line.text and line.role == "selected" for line in frame.lines)
    assert any("30/30" in line.text for line in frame.lines)


def test_layout_persistence_and_legacy_file(tmp_path):
    path = tmp_path / "appearance.yaml"
    path.write_text("palette: classic\nspacing: compact\n")
    assert load_appearance(path) == Appearance("classic", "compact", "centered")
    prefs = Appearance("classic", "compact", "cascading")
    save_appearance(prefs, path)
    assert load_appearance(path) == prefs


@pytest.mark.parametrize("value", ["invalid", False, None])
def test_layout_validation(value):
    with pytest.raises(ValueError, match="layout"):
        Appearance(layout=value)


@pytest.mark.parametrize("finish", ["save", "cancel"])
def test_settings_layout_preview(monkeypatch, finish):
    pending = iter(["layout", "cascading", "preview", None, finish])
    drafts = []
    previews = []
    def select(screen, title, items, **kwargs):
        drafts.append(kwargs["appearance"].layout)
        if title.startswith("Preview"):
            previews.append(kwargs["child_panels"]["new"])
        return next(pending)
    saved = []
    monkeypatch.setattr(appearance_menu, "load_appearance", Appearance)
    monkeypatch.setattr(appearance_menu, "choose", select)
    monkeypatch.setattr(appearance_menu, "save_appearance", saved.append)
    appearance_menu.edit_appearance(None)
    assert drafts == ["centered", "centered", "cascading", "cascading", "cascading"]
    assert previews[0].title == "New examination"
    assert saved == ([Appearance(layout="cascading")] if finish == "save" else [])


class Screen:
    def __init__(self, keys):
        self.keys = iter(keys)
        self.size = (25, 100)
        self.frames = []

    def getmaxyx(self):
        return self.size

    def get_wch(self):
        key = next(self.keys)
        if key == curses.KEY_RESIZE:
            self.size = (25, 40) if self.size[1] == 100 else (25, 100)
        return key

    def keypad(self, value):
        pass

    def erase(self):
        self.frames.append([])

    def addnstr(self, y, x, text, length, attr):
        h, w = self.size
        assert 0 <= y < h and 0 <= x < w - 1
        assert x + len(text[:length]) <= w - 1
        self.frames[-1].append(text)

    def refresh(self):
        pass


def test_preview_follows_highlight_and_resize():
    screen = Screen([curses.KEY_RESIZE, curses.KEY_RESIZE, "j", "k", "\n"])
    result = choose(screen, "Main Menu", LEFT, navigation=True,
                    appearance=Appearance(layout="cascading"),
                    child_panels={"new": MenuPanel("New examination", RIGHT)})
    assert result == "new"
    visible = [any("Configure examination" in text for text in frame) for frame in screen.frames]
    assert visible == [True, False, True, False, True]


def test_centered_preference_ignores_related_panels():
    screen = Screen(["\n"])
    assert choose(screen, "Main Menu", LEFT, navigation=True, appearance=Appearance(),
                  child_panels={"new": MenuPanel("New examination", RIGHT)}) == "new"
    assert not any("Configure examination" in text for text in screen.frames[0])


def test_parent_panel_visible_but_inactive():
    screen = Screen(["j", "\n"])
    assert choose(screen, "New examination", RIGHT, navigation=True,
                  appearance=Appearance(layout="cascading"),
                  parent_panel=MenuPanel("Main Menu", LEFT, "new")) == "subset"
    assert all(any("Main Menu" in text for text in frame) for frame in screen.frames)


def test_navigation_passes_parent_and_child_context(monkeypatch):
    nav = MenuNavigation()
    nav.enter("management")
    nav.enter("coverage-groups")
    nav.remember("groups")
    nav.back()
    seen = []
    def select(screen, title, items, **kwargs):
        seen.append((title, kwargs["parent_panel"], kwargs["child_panels"]))
        return "coverage-groups" if len(seen) == 1 else None if len(seen) < 4 else "quit"
    monkeypatch.setattr(menu, "choose", select)
    assert menu.select_action(None, "db", nav) is None
    assert seen[0][1].title == "ham-lme | Main Menu"
    assert seen[0][2]["coverage-groups"].initial_key == "groups"
    assert seen[1][1].title == "Manage"
    assert seen[1][1].initial_key == "coverage-groups"


@pytest.mark.parametrize("layout", ["centered", "cascading"])
@pytest.mark.parametrize("right", ["l", curses.KEY_RIGHT])
def test_horizontal_open(layout, right):
    screen = Screen([right])
    assert choose(screen, "Main Menu", LEFT, navigation=True,
                  appearance=Appearance(layout=layout),
                  child_panels={"new": MenuPanel("New examination", RIGHT)}) == "new"


@pytest.mark.parametrize("layout", ["centered", "cascading"])
@pytest.mark.parametrize("left", ["h", curses.KEY_LEFT])
def test_horizontal_back(layout, left):
    screen = Screen([left])
    assert choose(screen, "New examination", RIGHT, navigation=True,
                  appearance=Appearance(layout=layout),
                  parent_panel=MenuPanel("Main Menu", LEFT, "new")) is None


@pytest.mark.parametrize("left,right", [("h", "l"), (curses.KEY_LEFT, curses.KEY_RIGHT)])
def test_horizontal_root_and_leaf_noop(left, right):
    screen = Screen([left, "j", right, "\n"])
    assert choose(screen, "Main Menu", LEFT, navigation=True,
                  appearance=Appearance(layout="cascading"),
                  child_panels={"new": MenuPanel("New examination", RIGHT)}) == "resume"
    assert len(screen.frames) == 4


def test_horizontal_navigation_after_resize():
    screen = Screen([curses.KEY_RESIZE, "l"])
    assert choose(screen, "Main Menu", LEFT, navigation=True,
                  appearance=Appearance(layout="cascading"),
                  child_panels={"new": MenuPanel("New examination", RIGHT)}) == "new"
    assert not any("Configure examination" in text for text in screen.frames[-1])


@pytest.mark.parametrize("keys", [
    ["l", "j", "\n", "h", "l", "\n", "h", "q"],
    [curses.KEY_RIGHT, curses.KEY_DOWN, "\n", curses.KEY_LEFT, curses.KEY_RIGHT, "\n", curses.KEY_LEFT, "q"],
])
def test_horizontal_navigation_preserves_selection(monkeypatch, keys):
    from ham_lme import selector
    monkeypatch.setattr(selector, "menu_appearance", lambda: Appearance(layout="cascading"))
    calls = []
    monkeypatch.setattr(menu, "subset_exam", lambda *a: calls.append("subset"))
    monkeypatch.setattr(menu, "new_exam", lambda *a: pytest.fail("selection lost"))
    nav = MenuNavigation()
    assert menu.select_action(Screen(keys), "db", nav) is None
    assert calls == ["subset", "subset"]
    assert nav.path == ["main"]
    assert nav.selected == "new"


@pytest.mark.parametrize("active", ["left", "right"])
def test_ascii_lineage_joins_panels(active):
    frame = adjacent_frame(Selection(LEFT), "Main Menu", Selection(RIGHT),
                           "New examination", 25, 100, active=active)
    connector = next(line for line in frame.lines if line.text == "--->")
    before = next(line for line in frame.lines if line.y == connector.y
                  and line.x + len(line.text) == connector.x)
    after = next(line for line in frame.lines if line.y == connector.y
                 and line.x == connector.x + len(connector.text))
    assert before.text.endswith("+")
    assert after.text.startswith("+")


def test_preview_horizontal_round_trip(monkeypatch):
    steps = iter(["new", None, None])
    seen = []
    def select(screen, title, items, **kwargs):
        seen.append((title, kwargs))
        return next(steps)
    monkeypatch.setattr(appearance_menu, "choose", select)
    appearance_menu.preview_appearance(None, Appearance(layout="cascading"))
    assert seen[1][0] == "New examination"
    assert seen[1][1]["parent_panel"].initial_key == "new"
    assert seen[2][1]["initial_key"] == "new"
