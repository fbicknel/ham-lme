import pytest

from ham_lme import menu


def scripted_choices(monkeypatch, steps):
    pending = iter(steps)
    def choose(screen, title, items, **kwargs):
        expected, initial, answer = next(pending)
        assert title == expected
        assert kwargs.get("initial_key") == initial
        assert answer is None or answer in [item.key for item in items]
        return answer
    monkeypatch.setattr(menu, "choose", choose)
    return pending


@pytest.mark.parametrize("action", ["rename", "delete"])
def test_exam_management_cancel_returns_to_action(monkeypatch, action):
    row = dict(id=7, name="Old", archived=False, completed=False, created="2026-11-29")
    monkeypatch.setattr(menu, "list_sessions", lambda *a, **k: [row])
    pending = scripted_choices(monkeypatch, [
        ("Manage examinations", None, "7"),
        ("#7 Old", None, action),
        ("#7 Old", action, None),
        ("Manage examinations", "7", None),
    ])
    monkeypatch.setattr(menu, "prompt", lambda *a: None)
    for name in ("rename_session", "discard_session"):
        monkeypatch.setattr(menu, name, lambda *a: pytest.fail("unexpected write"))
    menu.manage(None, "db")
    assert next(pending, None) is None


def test_group_report_returns_to_action(monkeypatch):
    from ham_lme import groups
    group = dict(id=7, name="Study", archived_at=None, session_ids=[])
    monkeypatch.setattr(groups, "list_groups", lambda *a, **k: [group])
    monkeypatch.setattr(groups, "group_details", lambda *a: group)
    monkeypatch.setattr(menu, "list_sessions", lambda *a, **k: [])
    pending = scripted_choices(monkeypatch, [
        ("Manage examination groups", None, "7"),
        ("Study", None, "members"),
        ("Study", None, "back"),
        ("Study", "members", "back"),
        ("Manage examination groups", "7", None),
    ])
    assert menu.manage_groups(None, "db") is None
    assert next(pending, None) is None


def test_repair_mode_cancel_returns_to_size(monkeypatch):
    from ham_lme import groups
    pending = scripted_choices(monkeypatch, [("Repair examination mode", None, None)])
    values = iter(["12", None])
    defaults = []
    def prompt(screen, title, default):
        defaults.append(default)
        return next(values)
    monkeypatch.setattr(menu, "prompt", prompt)
    monkeypatch.setattr(groups, "repair_group", lambda *a, **k: pytest.fail("unexpected repair"))
    assert menu.execute_group_action(None, "db", 1, {}, [], [], "repair") is None
    assert defaults == ["50", "12"]
    assert next(pending, None) is None


@pytest.mark.parametrize("result", [None, menu._SAVED, (42, {})])
def test_coverage_return_and_save(monkeypatch, result):
    from ham_lme import coverage
    row = dict(population=10, answered=2, allocated=4)
    monkeypatch.setattr(coverage, "coverage_report", lambda path: dict(row, classes={"T": row}))
    steps = [("Repertoire coverage", None, "T")]
    if result is None:
        steps.append(("Repertoire coverage", "T", None))
    pending = scripted_choices(monkeypatch, steps)
    def new_exam(*a, **kw):
        assert kw["saved_result"] is menu._SAVED
        return result
    monkeypatch.setattr(menu, "new_exam", new_exam)
    assert menu.show_coverage(None, "db") == ((42, {}) if isinstance(result, tuple) else None)
    assert next(pending, None) is None


@pytest.mark.parametrize("action", ["start-managed", "rename-managed", "delete-managed"])
def test_managed_subset_cancel_restores_selection(monkeypatch, action):
    monkeypatch.setattr(menu, "members", lambda *a: ["Alpha", "Beta"])
    monkeypatch.setattr(menu, "member_path", lambda *a: "beta.json")
    pending = scripted_choices(monkeypatch, [
        ("Select subset", None, "Beta"), ("Select subset", "Beta", None),
    ])
    monkeypatch.setattr(menu, "subset_exam", lambda *a, **k: None)
    monkeypatch.setattr(menu, "prompt", lambda *a: None)
    monkeypatch.setattr(menu, "rename_member", lambda *a: pytest.fail("unexpected rename"))
    monkeypatch.setattr(menu, "delete_member", lambda *a: pytest.fail("unexpected deletion"))
    assert menu.managed_subset_action(None, "db", action) is None
    assert next(pending, None) is None


def test_managed_subset_saved_returns_to_menu(monkeypatch):
    monkeypatch.setattr(menu, "members", lambda *a: ["Alpha"])
    monkeypatch.setattr(menu, "member_path", lambda *a: "alpha.json")
    pending = scripted_choices(monkeypatch, [("Select subset", None, "Alpha")])
    monkeypatch.setattr(menu, "subset_exam", lambda *a, **k: k["saved_result"])
    assert menu.managed_subset_action(None, "db", "start-managed") is None
    assert next(pending, None) is None


@pytest.mark.parametrize("managed", [False, True])
def test_export_cancel_restores_exam(monkeypatch, managed):
    monkeypatch.setattr(menu, "list_sessions", lambda *a, **k: [dict(id=7, name="Exam", population=5)])
    pending = scripted_choices(monkeypatch, [
        ("Save original examination population", None, "7"),
        ("Save original examination population", "7", None),
    ])
    monkeypatch.setattr(menu, "prompt", lambda *a: None)
    monkeypatch.setattr(menu, "save_subset", lambda *a: pytest.fail("unexpected save"))
    menu.export_subset(None, "db", managed=managed)
    assert next(pending, None) is None
