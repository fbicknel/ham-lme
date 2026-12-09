import pytest

from ham_lme import menu
from ham_lme.menu_navigation import collect_steps
from ham_lme.config import Config


def test_collect_steps_restores_previous_values():
    events = []
    answers = iter(["first", "second", None, "changed", ""])
    def step(index):
        def read(earlier, previous):
            events.append((index, earlier, previous))
            return next(answers)
        return read
    assert collect_steps(step(0), step(1), step(2)) == ("first", "changed", "")
    assert events == [
        (0, (), None), (1, ("first",), None),
        (2, ("first", "second"), None),
        (1, ("first",), "second"), (2, ("first", "changed"), None),
    ]


def test_collect_steps_cancels_at_root():
    assert collect_steps(lambda *a: None, lambda *a: pytest.fail("advanced")) is None


def test_new_exam_back_from_form_and_mode(sample_db, monkeypatch):
    from types import SimpleNamespace
    choices = iter([("T",), "adaptive", None, None])
    events = []
    def choose(screen, title, items, **kwargs):
        events.append((title, kwargs))
        return next(choices)
    monkeypatch.setattr(menu, "choose", choose)
    monkeypatch.setattr(menu, "load_config", lambda: Config())
    monkeypatch.setattr(menu, "select_questions", lambda *a, **k: [SimpleNamespace(id=1)])
    monkeypatch.setattr(menu, "edit_form", lambda *a: None)
    monkeypatch.setattr(menu, "create_session", lambda *a, **k: pytest.fail("wrote session"))
    assert menu.new_exam(None, sample_db) is None
    assert [title for title, _ in events] == [
        "Select question pools", "Select examination type",
        "Select examination type", "Select question pools"]
    assert events[2][1]["initial_key"] == "adaptive"
    assert events[3][1]["selected"] == ("T",)


def test_fixed_subset_back_to_mode_and_filename(monkeypatch):
    choices = iter(["conventional", None])
    prompts = iter(["test.json", None])
    events = []
    def choose(screen, title, items, **kwargs):
        events.append(("mode", kwargs.get("initial_key")))
        return next(choices)
    def prompt(screen, title, default=""):
        events.append(("file", default))
        return next(prompts)
    monkeypatch.setattr(menu, "prompt", prompt)
    monkeypatch.setattr(menu, "choose", choose)
    monkeypatch.setattr(menu, "load_subset", lambda *a: [object()])
    monkeypatch.setattr(menu, "load_config", lambda: Config())
    monkeypatch.setattr(menu, "edit_form", lambda *a: None)
    monkeypatch.setattr(menu, "create_session", lambda *a, **k: pytest.fail("wrote session"))
    assert menu.subset_exam(None, "db") is None
    assert events == [("file", ""), ("mode", None), ("mode", "conventional"), ("file", "test.json")]


def test_group_back_to_previous_choices(monkeypatch):
    from ham_lme import groups
    choices = iter([("T",), "full", "conventional", None, None, None])
    prompts = iter(["Group", None, None])
    events = []
    def choose(screen, title, items, **kwargs):
        events.append((title, kwargs))
        return next(choices)
    monkeypatch.setattr(menu, "choose", choose)
    monkeypatch.setattr(menu, "prompt", lambda *a: next(prompts))
    monkeypatch.setattr(groups, "generate_group", lambda *a, **k: pytest.fail("wrote group"))
    menu.new_group(None, "db")
    assert [title for title, _ in events] == [
        "Select group question pools", "Group coverage", "Group examination type",
        "Group examination type", "Group coverage", "Select group question pools"]
    assert events[3][1]["initial_key"] == "conventional"
    assert events[4][1]["initial_key"] == "full"
    assert events[5][1]["selected"] == ("T",)


@pytest.mark.parametrize("lineage", [False, True])
def test_resume_cancel_restores_picker(monkeypatch, lineage):
    items = ([menu.Item("lineage:1", "Family", folded=True),
              menu.Item("7", "Review", parent="lineage:1")] if lineage else
             [menu.Item("7", "Exam")])
    steps = ([("Resume examination", None, "lineage:1"),
              ("Examination history", None, "7"),
              ("Examination history", "7", None),
              ("Resume examination", "lineage:1", None)] if lineage else
             [("Resume examination", None, "7"), ("Resume examination", "7", None)])
    pending = iter(steps)
    def choose(screen, title, items, **kwargs):
        expected_title, expected_key, result = next(pending)
        assert title == expected_title
        assert kwargs.get("initial_key") == expected_key
        return result
    monkeypatch.setattr(menu, "list_sessions", lambda *a, **k: [])
    monkeypatch.setattr(menu, "grouped_picker", lambda *a: items)
    monkeypatch.setattr(menu, "choose", choose)
    monkeypatch.setattr(menu, "prompt", lambda *a: None)
    assert menu.execute_action(None, "db", "resume") is None
    assert next(pending, None) is None


def test_review_cancel_minutes_restores_mode(sample_db, monkeypatch):
    from types import SimpleNamespace
    choices = iter(["weak", None])
    events = []
    def choose(screen, title, items, **kwargs):
        events.append(kwargs.get("initial_key"))
        return next(choices)
    monkeypatch.setattr(menu, "load_config", lambda: Config())
    monkeypatch.setattr(menu, "review_population", lambda *a: ([SimpleNamespace(id=1)], None))
    monkeypatch.setattr(menu, "focus_items", lambda *a, **k: [menu.Item("weak", "Weak")])
    monkeypatch.setattr(menu, "choose", choose)
    monkeypatch.setattr(menu, "prompt", lambda *a: None)
    monkeypatch.setattr(menu, "review_session", lambda *a, **k: pytest.fail("wrote review"))
    assert menu.prepare_existing_exam(None, sample_db, "review", 7) is None
    assert events == [None, "weak"]
