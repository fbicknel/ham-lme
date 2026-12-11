import curses

import pytest

from ham_lme import appearance_menu, menu


@pytest.fixture(autouse=True)
def isolated_navigation_context(monkeypatch):
    # Selector-only tests use an abstract menu without a learner database.
    monkeypatch.setattr(menu,"active_context",lambda path:None)
from ham_lme.appearance import Appearance, load_appearance, save_appearance
from ham_lme.menu_layout import adjacent_frame, cascade_frame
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
    encoding = 'utf-8'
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
    connector = next(line for line in frame.lines if line.text == "────")
    before = next(line for line in frame.lines if line.y == connector.y
                  and line.x + len(line.text) == connector.x)
    after = next(line for line in frame.lines if line.y == connector.y
                 and line.x == connector.x + len(connector.text))
    assert before.text.endswith("├")
    assert after.text.startswith(("┬", "┤", "┴", "┼"))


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


def panel_position(frame, title):
    line = next(line for line in frame.lines if line.text.startswith(("┌", "┬")) and title in line.text)
    return line.x, line.y, len(line.text)


@pytest.mark.parametrize("width", [90, 120, 180])
def test_active_panel_stationary_across_sibling_previews(width):
    root = Selection((
        Item("short", "Short >"), Item("leaf", "Leaf"),
        Item("long", "Long >"),
    ))
    children = {
        "short": (Selection([Item("a", "Alpha")]), "Short submenu"),
        "long": (Selection([Item("b", "A substantially wider submenu choice",
                                 "An even longer contextual description for sizing")]), "Long submenu"),
    }
    positions = []
    for key in ("short", "leaf", "long", "leaf", "short"):
        root.restore(key)
        frame = cascade_frame((), root, "Root", children, 25, width)
        assert frame is not None
        positions.append(panel_position(frame, "Root"))
        assert any("Short submenu" in line.text for line in frame.lines) == (key == "short")
        assert any("Long submenu" in line.text for line in frame.lines) == (key == "long")
    assert len(set(positions)) == 1


def test_three_panel_lineage_and_reverse_depth():
    root = Selection(LEFT)
    middle = Selection((Item("child", "Child >"), Item("leaf", "Leaf")))
    leaf = Selection(RIGHT)
    root_children = {"new": (middle, "Middle")}
    middle_children = {"child": (leaf, "Third")}
    initial = cascade_frame((), root, "Root", root_children, 25, 150)
    deeper = cascade_frame(((root, "Root"),), middle, "Middle", middle_children, 25, 150)
    assert panel_position(deeper, "Root")[0] < panel_position(initial, "Root")[0]
    assert sum(line.text == "────" for line in deeper.lines) == 2
    assert sum(line.role == "selected" for line in deeper.lines) == 1
    assert any(line.role == "trail" and "New examination" in line.text for line in deeper.lines)
    assert any("Third" in line.text for line in deeper.lines)
    middle.restore("leaf")
    without_preview = cascade_frame(((root, "Root"),), middle, "Middle", middle_children, 25, 150)
    assert not any("Third" in line.text for line in without_preview.lines)
    assert panel_position(without_preview, "Root") == panel_position(deeper, "Root")
    assert panel_position(without_preview, "Middle") == panel_position(deeper, "Middle")
    middle.restore("child")
    entered = cascade_frame(((root, "Root"), (middle, "Middle")), leaf, "Third", {}, 25, 150)
    assert sum(line.role == "trail" for line in entered.lines) == 2
    assert sum(line.role == "selected" for line in entered.lines) == 1
    back = cascade_frame((), root, "Root", root_children, 25, 150)
    assert panel_position(back, "Root") == panel_position(initial, "Root")


@pytest.mark.parametrize("width", [76, 110, 180])
def test_deep_cascade_bounds_and_no_overlap(width):
    root = Selection(LEFT)
    middle = Selection((Item("child", "Child >"), Item("leaf", "Leaf")))
    child = Selection(RIGHT)
    frame = cascade_frame(((root, "Root"),), middle, "Middle",
                          {"child": (child, "Third")}, 12, width)
    assert frame is not None
    assert any("Middle" in line.text for line in frame.lines)
    assert any("Third" in line.text for line in frame.lines)
    cells = set()
    for line in frame.lines:
        assert 0 <= line.y < 12
        assert 0 <= line.x < width - 1
        assert line.x + len(line.text) <= width - 1
        for col in range(line.x, line.x + len(line.text)):
            assert (line.y, col) not in cells
            cells.add((line.y, col))
    if width == 76:
        assert not any("Root" in line.text for line in frame.lines)


def test_narrow_cascade_consistent_fallback():
    state = Selection(LEFT)
    children = {"new": (Selection(RIGHT), "Child")}
    assert cascade_frame((), state, "Root", children, 25, 40) is None
    state.restore("resume")
    assert cascade_frame((), state, "Root", children, 25, 40) is None


def test_actual_menu_passes_full_ancestry(monkeypatch):
    nav = MenuNavigation()
    nav.enter("management")
    nav.enter("coverage-groups")
    seen = []
    def select(screen, title, items, **kwargs):
        seen.append(tuple(panel.title for panel in kwargs["ancestor_panels"]))
        return None
    monkeypatch.setattr(menu, "choose", select)
    assert menu.select_action(None, "db", nav) is None
    assert seen == [("ham-lme | Main Menu", "Manage"), ("ham-lme | Main Menu",), ()]


def test_keyboard_vertical_movement_keeps_panel_geometry():
    class PositionScreen(Screen):
        def erase(self):
            super().erase()
            self.positions = getattr(self, "positions", [])
            self.positions.append([])
        def addnstr(self, y, x, text, length, attr):
            super().addnstr(y, x, text, length, attr)
            if text.startswith(("┌", "┬")) and "Main Menu" in text:
                self.positions[-1].append((x, y, len(text)))
    screen = PositionScreen(["j", "k", "j", "q"])
    assert choose(screen, "Main Menu", LEFT, navigation=True,
                  appearance=Appearance(layout="cascading"),
                  child_panels={"new": MenuPanel("New examination", RIGHT)}) is None
    assert len(screen.positions) == 4
    assert all(p == screen.positions[0] and p for p in screen.positions)


@pytest.mark.parametrize("key,title,choice", [
    ("palette", "Color palette", "classic"),
    ("spacing", "Menu spacing", "compact"),
    ("layout", "Menu layout", "cascading"),
])
@pytest.mark.parametrize("finish", ["save", "cancel"])
def test_settings_real_ancestry_and_draft(monkeypatch, key, title, choice, finish):
    from dataclasses import replace
    original = Appearance()
    saved = []
    root_title, root_items = menu.NAVIGATION_MENUS["main"]
    root = MenuPanel(root_title, root_items, "settings")
    answers = iter([key, choice, finish])
    seen = []
    def select(screen, title, items, **kwargs):
        seen.append((title, kwargs))
        return next(answers)
    monkeypatch.setattr(appearance_menu, "load_appearance", lambda: original)
    monkeypatch.setattr(appearance_menu, "save_appearance", saved.append)
    monkeypatch.setattr(appearance_menu, "choose", select)
    appearance_menu.edit_appearance(None, ancestors=(root,))
    assert seen[0][1]["ancestor_panels"] == (root,)
    assert seen[0][1]["child_panels"][key].title == title
    assert seen[1][0] == title
    assert seen[1][1]["ancestor_panels"][0] == root
    assert seen[1][1]["ancestor_panels"][-1].initial_key == key
    expected = replace(original, **{key: choice})
    assert seen[2][1]["appearance"] == expected
    assert seen[2][1]["initial_key"] == key
    assert seen[2][1]["child_panels"][key].initial_key == choice
    assert saved == ([expected] if finish == "save" else [])


def test_main_settings_preview_and_return(monkeypatch):
    draft = Appearance(layout="cascading")
    monkeypatch.setattr(menu, "menu_appearance", lambda: draft)
    seen = []
    answers = iter(["settings", "quit"])
    def select(screen, title, items, **kwargs):
        seen.append(kwargs)
        return next(answers)
    monkeypatch.setattr(menu, "choose", select)
    entered = []
    monkeypatch.setattr(menu, "edit_appearance", lambda screen, **kw: entered.append(kw))
    assert menu.select_action(None, "db") is None
    assert seen[0]["child_panels"]["settings"] == appearance_menu.settings_panel(draft)
    assert entered[0]["ancestors"][0].initial_key == "settings"
    assert seen[1]["initial_key"] == "settings"


@pytest.mark.parametrize("width", [40, 180])
def test_settings_cascade_keyboard_round_trip(monkeypatch, width):
    original = Appearance(layout="cascading")
    monkeypatch.setattr(appearance_menu, "load_appearance", lambda: original)
    saved = []
    monkeypatch.setattr(appearance_menu, "save_appearance", saved.append)
    title, items = menu.NAVIGATION_MENUS["main"]
    screen = Screen(["l", "h", "j", "l", "h", "q"])
    screen.size = (25, width)
    assert appearance_menu.edit_appearance(screen, ancestors=(MenuPanel(title, items, "settings"),)) is None
    assert not saved
    assert len(screen.frames) == 6
    if width == 180:
        assert any("Main Menu" in text for text in screen.frames[0])
        assert any("Color palette" in text for text in screen.frames[1])
        assert any("Menu spacing" in text for text in screen.frames[4])
    else:
        assert not any("Main Menu" in text for text in screen.frames[0])
