import pytest
from ham_lme import menu


@pytest.fixture(autouse=True)
def isolated_navigation_context(monkeypatch):
    # Selector-only tests use an abstract menu without a learner database.
    monkeypatch.setattr(menu,"active_context",lambda path:None)


def test_study_options():
    assert menu.study_options("") == {}
    assert menu.study_options("  ") == {}
    assert menu.study_options("5") == {"minutes":5.0}
    assert menu.study_options(".5") == {"minutes":.5}


def test_study_validation():
    for value in ("0","-1","nan","inf","abc"):
        assert menu.validate_study({"minutes":value})
    assert menu.validate_study({"minutes":"5"}) is None


def test_timed_subset(monkeypatch):
    monkeypatch.setattr(menu,"load_subset",lambda *a: [object()])
    monkeypatch.setattr(menu,"choose",lambda *a, **kw: "conventional")
    monkeypatch.setattr(menu,"edit_form",lambda *a: ("start",dict(name="Study",
        minutes="5",instant=True,active_right=False,show_active_mastery=False)))
    def create(*a,**kw):
        assert "minutes" not in kw["presentation_options"]
        return 42
    monkeypatch.setattr(menu,"create_session",create)
    sid, options = menu.subset_exam(None,None,"subset.json")
    assert sid == 42
    assert options["minutes"] == 5


def test_timed_resume(monkeypatch):
    choices = iter(["resume","7"])
    monkeypatch.setattr(menu,"choose",lambda *a, **kw: next(choices))
    monkeypatch.setattr(menu,"list_sessions",lambda *a, include_archived=False: [])
    monkeypatch.setattr(menu,"grouped_picker",lambda *a: [menu.Item("7", "Test")])
    monkeypatch.setattr(menu,"prompt",lambda *a: "2.5")
    monkeypatch.setattr(menu,"presentation_options",lambda *a: {"instant":True})
    assert menu.select_action(None,None) == (7,{"instant":True,"minutes":2.5})
