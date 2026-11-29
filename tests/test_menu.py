from ham_lme import menu, cli
from ham_lme.database import migrate


def test_picker_filters():
    rows = [dict(id=i, name=None, created="2026-11-29", answered=2,
                 mastered=1, population=5, completed=done, archived=archived)
            for i, done, archived in [(1,False,False),(2,True,False),(3,False,True)]]
    assert [i.key for i in menu.picker_items(rows, "resume")] == ["1"]
    assert [i.key for i in menu.picker_items(rows, "review")] == ["2"]


def test_entrypoints(tmp_path, monkeypatch):
    path = tmp_path / "test.db"
    migrate(path)
    calls = []
    monkeypatch.setattr(menu, "launch", calls.append)
    cli.main(["--db", str(path)])
    cli.main(["--db", str(path), "menu"])
    assert calls == [path, path]


def test_new_exam_cancel(monkeypatch):
    monkeypatch.setattr(menu, "prompt", lambda *a: None)
    assert menu.new_exam(None, None) is None


def test_new_exam_options(monkeypatch):
    answers = iter(["adaptive", ("T", "G"), ("instant",), "start"])
    prompts = iter(["Practice", "10"])
    monkeypatch.setattr(menu, "choose", lambda *a, **k: next(answers))
    monkeypatch.setattr(menu, "prompt", lambda *a, **k: next(prompts))
    calls = []
    monkeypatch.setattr(menu, "select_questions", lambda *a, **k: calls.append((a,k)) or ["q"])
    monkeypatch.setattr(menu, "create_session", lambda *a, **k: 42)
    from ham_lme.config import Config
    monkeypatch.setattr(menu, "load_config", Config)
    assert menu.new_exam(None, "db") == (42, {"new_examination": True, "instant": True})
    assert calls[0][0] == ("db", 10, ("T", "G"))
    assert calls[1][0] == ("db", None, ("T", "G"))


def test_launch_returns_to_menu(monkeypatch):
    results = iter([(42, {"instant": True}), None])
    monkeypatch.setattr(menu.curses, "wrapper", lambda *a: next(results))
    calls = []
    monkeypatch.setattr(menu, "run", lambda *a, **k: calls.append((a,k)))
    menu.launch("db")
    assert calls == [(("db",42), {"instant":True})]


import pytest


@pytest.mark.parametrize("action,answer,archived,expected", [
    ("rename", "New name", False, ("rename", 7, "New name")),
    ("rename", "", False, ("rename", 7, None)),
    ("archive", None, False, ("archive", 7, True)),
    ("restore", None, True, ("archive", 7, False)),
    ("delete", "DELETE 7", False, ("delete", 7)),
    ("delete", "DELETE 8", False, None),
    ("delete", None, True, None),
    ("rename", None, False, None),
])
def test_manage(monkeypatch, action, answer, archived, expected):
    row = dict(id=7, name="Old", archived=archived, completed=False, created="2026-11-29")
    monkeypatch.setattr(menu, "list_sessions", lambda *a, **k: [row])
    choices = iter(["7", action, None])
    monkeypatch.setattr(menu, "choose", lambda *a, **k: next(choices))
    monkeypatch.setattr(menu, "prompt", lambda *a, **k: answer)
    calls = []
    monkeypatch.setattr(menu, "rename_session", lambda path, *a: calls.append(("rename", *a)))
    monkeypatch.setattr(menu, "archive_session", lambda path, *a: calls.append(("archive", *a)))
    monkeypatch.setattr(menu, "discard_session", lambda path, *a: calls.append(("delete", *a)))
    menu.manage(None, "db")
    assert calls == ([] if expected is None else [expected])
