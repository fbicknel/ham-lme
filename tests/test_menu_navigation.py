import curses

import pytest

from ham_lme import menu


@pytest.fixture(autouse=True)
def isolated_navigation_context(monkeypatch):
    # Selector-only tests use an abstract menu without a learner database.
    monkeypatch.setattr(menu,"active_context",lambda path:None)
from ham_lme.menu_navigation import MenuNavigation
from ham_lme.selector import Item, Selection, choose


@pytest.mark.parametrize("key,expected", [("b", "b"), ("missing", "a"), ("disabled", "a"), (None, "a")])
def test_restore_selection(key, expected):
    items = [Item("disabled", "Disabled", enabled=False),
             Item("a", "A"), Item("b", "B")]
    state = Selection(items, initial_key=key)
    assert state.result() == expected
    reordered = Selection([items[2], items[0], items[1]], initial_key="a")
    assert reordered.result() == "a"


def test_navigation_path_and_independent_selection():
    nav = MenuNavigation()
    assert not nav.back()
    nav.enter("management")
    nav.enter("library")
    nav.remember("delete-managed")
    assert nav.back() and nav.current == "management"
    assert nav.selected == "library"
    assert nav.back() and nav.selected == "management"
    nav.enter("management")
    nav.enter("library")
    assert nav.selected == "delete-managed"


def scripted_choose(monkeypatch, steps):
    pending = iter(steps)
    def select(screen, title, items, **kwargs):
        expected_title, expected_initial, result = next(pending)
        assert title == expected_title
        assert kwargs.get("initial_key") == expected_initial
        assert kwargs["navigation"]
        assert result is None or result in [item.key for item in items]
        return result
    monkeypatch.setattr(menu, "choose", select)
    return pending


def test_main_menu_hierarchy_and_back(monkeypatch):
    steps = [
        ("ham-lme | Main Menu", None, "management"),
        ("Manage", None, "coverage-groups"),
        ("Coverage groups", None, "new-group"),
        ("Coverage groups", "new-group", None),
        ("Manage", "coverage-groups", "library"),
        ("Subset library", None, "save-subset"),
        ("Subset library", "save-subset", "back"),
        ("Manage", "library", None),
        ("ham-lme | Main Menu", "management", "new"),
        ("New examination", None, "subset"),
        ("New examination", "subset", "back"),
        ("ham-lme | Main Menu", "new", "quit"),
    ]
    pending = scripted_choose(monkeypatch, steps)
    calls = []
    for name in ("new_group", "export_subset", "subset_exam"):
        monkeypatch.setattr(menu, name, lambda *a, name=name: calls.append(name))
    assert menu.select_action(None, "db") is None
    assert calls == ["new_group", "export_subset", "subset_exam"]
    assert next(pending, None) is None


def test_navigation_survives_examination_return(monkeypatch):
    pending = scripted_choose(monkeypatch, [
        ("ham-lme | Main Menu", None, "new"),
        ("New examination", None, "configure"),
        ("New examination", "configure", None),
        ("ham-lme | Main Menu", "new", None),
    ])
    monkeypatch.setattr(menu, "new_exam", lambda *a: (42, {"instant": True}))
    monkeypatch.setattr(menu.curses, "wrapper", lambda function, *a: function(None, *a))
    calls = []
    monkeypatch.setattr(menu, "run", lambda *a, **k: calls.append((a, k)))
    menu.launch("db")
    assert calls == [(("db", 42), {"instant": True, "menu": True})]
    assert next(pending, None) is None


@pytest.mark.parametrize("action,handler", [
    ("configure", "new_exam"), ("subset", "subset_exam"),
    ("coverage", "show_coverage"), ("manage", "manage"),
    ("new-group", "new_group"), ("groups", "manage_groups"),
    ("save-subset", "export_subset"),
])
def test_action_dispatch(monkeypatch, action, handler):
    sentinel = object()
    monkeypatch.setattr(menu, handler, lambda *a: sentinel)
    assert menu.execute_action(None, "db", action) is sentinel


@pytest.mark.parametrize("action", ["start-managed", "save-managed", "rename-managed", "delete-managed"])
def test_managed_subset_dispatch(monkeypatch, action):
    calls = []
    monkeypatch.setattr(menu, "members", lambda path: ["Example"])
    monkeypatch.setattr(menu, "choose", lambda *a: "Example")
    monkeypatch.setattr(menu, "member_path", lambda *a: "example.json")
    monkeypatch.setattr(menu, "subset_exam", lambda *a, **kw: calls.append(("start", a[-1])) or (7, {}))
    monkeypatch.setattr(menu, "export_subset", lambda *a, **kw: calls.append(("save", kw["managed"])))
    monkeypatch.setattr(menu, "rename_member", lambda *a: calls.append(("rename", *a[1:])))
    monkeypatch.setattr(menu, "delete_member", lambda *a: calls.append(("delete", a[-1])))
    monkeypatch.setattr(menu, "prompt", lambda *a: "DELETE" if action == "delete-managed" else "Renamed")
    result = menu.execute_action(None, "db", action)
    expected = {
        "start-managed": ("start", "example.json"),
        "save-managed": ("save", True),
        "rename-managed": ("rename", "Example", "Renamed"),
        "delete-managed": ("delete", "Example"),
    }
    assert calls == [expected[action]]
    assert result == ((7, {}) if action == "start-managed" else None)


def test_main_menu_is_learner_focused():
    _, items = menu.NAVIGATION_MENUS["main"]
    assert [item.key for item in items] == ["new", "resume", "review", "inspect-results", "coverage", "management", "settings", "quit"]
    for name, (_, items) in menu.NAVIGATION_MENUS.items():
        keys = [item.key for item in items]
        assert len(keys) == len(set(keys))
        if name != "main":
            assert keys[-1] == "back"
