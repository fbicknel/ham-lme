import curses
import pytest
from ham_lme.selector import Item, Selection, choose


ITEMS = [Item("security-risk", "Security and Risk Management"),
         Item("asset-security", "Asset Security"),
         Item("network", "Communication and Network Security")]


def test_incremental_search_and_selection():
    state = Selection(ITEMS, multiple=True, selected=["network"])
    state.search("AS")
    assert state.current.key == "asset-security"
    state.toggle()
    state.search("RISK")
    state.toggle()
    assert state.result() == ("security-risk", "asset-security", "network")
    state.clear_visible()
    assert state.result() == ("asset-security", "network")


def test_empty_and_duplicate():
    state = Selection(ITEMS)
    state.search("missing")
    state.move(1)
    assert state.result() is None
    assert state.window(2) == ()
    with pytest.raises(ValueError):
        Selection([ITEMS[0], ITEMS[0]])


def test_scroll_and_bounds():
    state = Selection([Item(str(i), f"Domain {i}") for i in range(30)])
    state.move(100)
    assert state.result() == "29"
    assert len(state.window(5)) == 5
    assert state.offset == 25
    state.move(-100)
    assert state.window(5)[0].key == "0"


class Screen:
    def __init__(self, keys):
        self.keys = iter(keys)
    def get_wch(self):
        return next(self.keys)
    def getmaxyx(self):
        return 12, 80
    def keypad(self, *args):
        pass
    def erase(self):
        pass
    def addnstr(self, *args):
        pass
    def refresh(self):
        pass


@pytest.mark.parametrize("keys,expected", [
    (["j", "\n"], "asset-security"),
    ([curses.KEY_DOWN, "\n"], "asset-security"),
    (["/", "n", "e", "t", "\n", "\n"], "network"),
    (["/", "x", "\x1b", "\n"], "security-risk"),
    (["\x1b"], None),
])
def test_choose(keys, expected):
    assert choose(Screen(keys), "Domains", ITEMS) == expected


def test_multiple_selection():
    assert choose(Screen([" ", "j", " ", "\n"]), "Domains", ITEMS,
                  multiple=True) == ("security-risk", "asset-security")


def test_select_all_filtered():
    assert choose(Screen(["/", "a", "s", "s", "\n", "a", "\n"]),
                  "Domains", ITEMS, multiple=True, selected=["network"]) == (
                      "asset-security", "network")


def test_disabled_navigation():
    items = [Item("a", "A"), Item("b", "B", enabled=False), Item("c", "C")]
    assert choose(Screen(["j", "\n"]), "Focus", items) == "c"
    state = Selection(items)
    state.search("b")
    assert state.result() is None
    state.search("")
    assert state.result() == "a"


def test_disabled_multiple():
    items = [Item("a", "A", enabled=False), Item("b", "B")]
    state = Selection(items, multiple=True, selected=["a"])
    state.select_all()
    assert state.result() == ("b",)


def test_group_folding_and_search():
    from ham_lme.selector import Item, Selection
    state = Selection([Item("g", "Group", folded=True),
                       Item("a", "Alpha", parent="g"), Item("b", "Beta", parent="g"),
                       Item("s", "Standalone")])
    assert [i.key for i in state.visible] == ["g", "s"]
    state.search("Beta")
    assert state.current.key == "b"
    state.search("")
    state.fold(False, all_groups=True)
    assert [i.key for i in state.visible] == ["g", "a", "b", "s"]
    state.fold(True, all_groups=True)
    assert [i.key for i in state.visible] == ["g", "s"]


@pytest.mark.parametrize("keys,expected", [
    ([" ", "j", "\n"], [("g", False)]),
    (["+", "-", "\n"], [("g", False), ("g", True)]),
    (["z", "a", "z", "M", "\n"], [("g", False), ("g", True)]),
])
def test_group_keyboard_aliases(keys, expected):
    items = [Item("g", "Group", folded=True), Item("a", "Alpha", parent="g")]
    events = []
    choose(Screen(keys), "Groups", items, on_fold=lambda group, folded: events.append((group, folded)))
    assert events == expected


class RecordingScreen(Screen):
    def __init__(self, keys, size=(12, 80)):
        super().__init__(keys)
        self.size = size
        self.frames = []

    def getmaxyx(self):
        return self.size

    def erase(self):
        self.frames.append([])

    def addnstr(self, y, x, text, length, attr):
        assert 0 <= y < self.size[0]
        self.frames[-1].append((y, text[:length]))


@pytest.mark.parametrize("multiple", [False, True])
def test_fixed_choice_search_disabled(multiple):
    screen = RecordingScreen(["/", "j", " ", "\n"] if multiple else ["/", "j", "\n"])
    assert choose(screen, "Fixed choices", ITEMS, multiple=multiple, searchable=False) == (
        ("asset-security",) if multiple else "asset-security")
    for frame in screen.frames:
        assert not any("Search:" in text or "/ search" in text for _, text in frame)
        assert any(y == 1 and "Security and Risk Management" in text for y, text in frame)


def test_searchable_data_list_keeps_filter():
    screen = RecordingScreen(["/", "n", "e", "t", "\n", "\n"])
    assert choose(screen, "Saved records", ITEMS) == "network"
    assert any("Search:" in text for _, text in screen.frames[0])
    assert any("Search: net" in text for _, text in screen.frames[-1])


def test_fixed_choice_recovers_search_row():
    screen = RecordingScreen(["\n"], size=(6, 80))
    assert choose(screen, "Fixed choices", ITEMS, searchable=False) == "security-risk"
    assert sum("Security" in text for y, text in screen.frames[0] if y in (1, 2)) == 2


def test_search_still_reaches_folded_records():
    items = [Item("g", "Group", folded=True), Item("a", "Hidden child", parent="g")]
    screen = RecordingScreen(["/", "h", "i", "d", "\n", "\n"])
    assert choose(screen, "Records", items) == "a"
