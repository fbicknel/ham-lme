import pytest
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
    monkeypatch.setattr(menu, "choose", lambda *a, **k: None)
    monkeypatch.setattr(menu, "edit_form", lambda *a: None)
    monkeypatch.setattr(menu, "create_session", lambda *a, **k: pytest.fail("Unexpected write"))
    assert menu.new_exam(None, None) is None


@pytest.mark.parametrize("default", [False, True])
def test_new_exam_options(monkeypatch, tmp_path, default):
    from types import SimpleNamespace
    path = tmp_path / "menu.db"
    migrate(path)
    for action in ("start", "save"):
        values = dict(name="Practice", mode="adaptive", count="10",
                      pool_T=True, pool_G=True, pool_E=False, instant=True,
                      active_right=False, show_active_mastery=False)
        def form(screen, title, fields, validate):
            assert next(f.value for f in fields if f.key == "show_active_mastery") is default
            return action, values
        monkeypatch.setattr(menu, "edit_form", form)
        calls = []
        created = []
        choices = iter([("T", "G"), "adaptive"])
        monkeypatch.setattr(menu, "choose", lambda *a, **k: next(choices))
        monkeypatch.setattr(menu, "select_questions", lambda *a, **k: calls.append((a,k)) or [SimpleNamespace(id=1)])
        monkeypatch.setattr(menu, "create_session", lambda *a, **k: created.append(k) or 42)
        from ham_lme.config import Config
        monkeypatch.setattr(menu, "load_config", lambda: Config(show_active_mastery=default))
        options = dict(instant=True, active_right=False, show_active_mastery=False)
        assert menu.new_exam(None, path) == ((42, dict(new_examination=True, **options)) if action == "start" else None)
        assert calls[0][0] == (path, None, ("T", "G"))
        assert calls[1][0] == (path, 10, ("T", "G"))
        assert created[0]["presentation_options"] == options


def test_launch_returns_to_menu(monkeypatch):
    results = iter([(42, {"instant": True}), None])
    monkeypatch.setattr(menu.curses, "wrapper", lambda *a: next(results))
    calls = []
    monkeypatch.setattr(menu, "run", lambda *a, **k: calls.append((a,k)))
    menu.launch("db")
    assert calls == [(("db",42), {"instant":True, "menu":True})]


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
    choices = iter(["7", action, None] if action == "delete" and answer == "DELETE 7"
                   else ["7", action, None, None])
    monkeypatch.setattr(menu, "choose", lambda *a, **k: next(choices))
    monkeypatch.setattr(menu, "prompt", lambda *a, **k: answer)
    calls = []
    monkeypatch.setattr(menu, "rename_session", lambda path, *a: calls.append(("rename", *a)))
    monkeypatch.setattr(menu, "archive_session", lambda path, *a: calls.append(("archive", *a)))
    monkeypatch.setattr(menu, "discard_session", lambda path, *a: calls.append(("delete", *a)))
    menu.manage(None, "db")
    assert calls == ([] if expected is None else [expected])


def test_focus_counts(tmp_path):
    from types import SimpleNamespace
    from datetime import datetime, timezone
    from contextlib import closing
    from ham_lme.database import connect
    from ham_lme.retention_policy import RetentionPolicy
    path = tmp_path / "counts.db"
    migrate(path)
    with closing(connect(path)) as db:
        items = menu.focus_items(db, [SimpleNamespace(id=1)], datetime.now(timezone.utc), RetentionPolicy())
    assert [(i.key, i.detail, i.enabled) for i in items] == [
        ("adaptive", "1", True), ("conventional", "1", True),
        ("weak", "0", False), ("due", "0", False), ("both", "0", False)]


def test_coverage_menu_unique_keys(sample_db, monkeypatch):
    from contextlib import closing
    from ham_lme.database import connect
    # Treat the fictional fixture as official only inside this temporary test DB.
    with closing(connect(sample_db)) as db, db:
        db.execute("UPDATE pool SET synthetic=0")
    def choose(screen, title, items, *, informational=False, searchable=True):
        assert not informational
        assert not searchable
        assert [item.key for item in items] == ["Total", "T", "G", "E"]
        assert all("Practiced: 0%" in item.label and "Exam coverage: 0%" in item.label for item in items)
        assert all(item.enabled for item in items)
        return None
    monkeypatch.setattr(menu, "choose", choose)
    menu.show_coverage(None, sample_db)


def test_new_group_menu(sample_db, monkeypatch):
    from ham_lme import groups
    choices = iter([("T",), "unallocated", "conventional", "back"])
    prompts = iter(["Study", "4"])
    monkeypatch.setattr(menu, "choose", lambda *a, **k: next(choices))
    monkeypatch.setattr(menu, "prompt", lambda *a, **k: next(prompts))
    calls = []
    monkeypatch.setattr(groups, "generate_group", lambda *a, **k: calls.append((a,k)) or 1)
    monkeypatch.setattr(groups, "group_details", lambda *a: dict(session_ids=[1,2],target_ids=[1,2,3]))
    menu.new_group(None, sample_db)
    assert calls[0][0] == (sample_db, "Study", 4, ("T",))
    assert calls[0][1]["coverage"] == "unallocated"
    assert calls[0][1]["adaptive"] is False


def test_group_resume_next(sample_db, monkeypatch):
    from ham_lme.groups import generate_group, group_details
    gid = generate_group(sample_db, "Study", 4, "T", synthetic=True, adaptive=False)
    first = group_details(sample_db, gid)["session_ids"][0]
    choices = iter([str(gid), "next"])
    monkeypatch.setattr(menu, "choose", lambda *a, **k: next(choices))
    monkeypatch.setattr(menu, "prompt", lambda *a, **k: "")
    assert menu.manage_groups(None, sample_db) == (first, {"instant": True})


@pytest.mark.parametrize("count,total,expected", [
    (0, 0, "n/a"), (0, 500, "0%"), (175, 500, "35%"),
    (1, 8, "13%"), (499, 500, "99%"), (500, 500, "100%"),
])
def test_coverage_percent(count, total, expected):
    assert menu.coverage_percent(count, total) == expected


def test_coverage_menu_summary(monkeypatch):
    from ham_lme import coverage
    row = dict(population=500, answered=175, allocated=499)
    empty = dict(population=0, answered=0, allocated=0)
    monkeypatch.setattr(coverage, "coverage_report",
                        lambda path: dict(row, classes={"T": row, "G": empty}))
    def choose(screen, title, items, *, informational=False, searchable=True):
        assert not informational
        assert not searchable
        assert [i.label for i in items] == [
            "Total: Practiced: 35% | Exam coverage: 99%",
            "T: Practiced: 35% | Exam coverage: 99%",
            "G: Practiced: n/a | Exam coverage: n/a",
        ]
        assert [i.enabled for i in items] == [True, True, False]
    monkeypatch.setattr(menu, "choose", choose)
    menu.show_coverage(None, "db")


def test_review_lineage_picker(sample_db):
    rows = [dict(id=i, name="Original" if i == 1 else None, created="2026-12-08",
                 answered=2, mastered=2, population=2, completed=True, archived=False,
                 source_session_id=parent) for i, parent in [(3,2),(2,1),(1,None)]]
    items = menu.grouped_picker(sample_db, rows, "review")
    assert [i.key for i in items] == ["lineage:1", "1", "3", "2"]
    assert items[0].folded
    assert all(i.parent == "lineage:1" for i in items[1:])


def test_unfinished_review_reachable(sample_db):
    rows = [dict(id=i, name=None, created="2026-12-08", answered=1, mastered=1,
                 population=2, completed=done, archived=False, source_session_id=parent)
            for i, done, parent in [(2,False,1),(1,True,None)]]
    items = menu.grouped_picker(sample_db, rows, "resume")
    assert [i.key for i in items] == ["lineage:1", "2"]
    assert items[1].enabled


@pytest.mark.parametrize("selection,expected", [("Total", ("T", "E")), ("T", ("T",)), ("G", None), (None, None)])
def test_coverage_study_scope(monkeypatch, selection, expected):
    from ham_lme import coverage
    row = dict(population=10, answered=3, allocated=5)
    empty = dict(population=0, answered=0, allocated=0)
    monkeypatch.setattr(coverage, "coverage_report", lambda path: dict(row, classes={"T": row, "G": empty, "E": row}))
    monkeypatch.setattr(menu, "choose", lambda *a, **kw: selection)
    calls = []
    monkeypatch.setattr(menu, "new_exam", lambda *a, **kw: calls.append(kw) or (7, {}))
    assert menu.show_coverage(None, "db") == ((7, {}) if expected else None)
    assert calls == ([dict(pools=expected, coverage=True, saved_result=menu._SAVED)] if expected else [])
