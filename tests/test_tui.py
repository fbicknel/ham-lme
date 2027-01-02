from ham_lme.engine import select_questions, evaluate
from ham_lme.tui import question_lines, evaluation_lines, wrap_lines, score_lines
from ham_lme.engine import statistics
from ham_lme.cli import main

def test_question_hides_identity(sample_db):
    q = select_questions(sample_db,1,"T",synthetic=True,seed=1)[0]
    lines = question_lines(q)
    assert q.official_id not in "\n".join(lines)
    assert all(any(line.startswith(c+". ") for line in lines) for c in "ABCD")

def test_evaluation(sample_db):
    q = select_questions(sample_db,1,"T",synthetic=True,seed=1)[0]
    a = evaluate(q,"AC")
    lines = evaluation_lines(a)
    assert q.official_id in lines[0]
    assert "Your answer: A (C)" in lines
    assert ("CORRECT" if a.correct else "INCORRECT") in lines

def test_wrapping():
    assert wrap_lines(["abcdef",""],3) == ["abc","def",""]

def test_score_lines():
    assert score_lines(statistics([]))[0] == "Overall: 0/0 correct; 0 qualifying correct"

def test_cli_seed(tmp_path):
    path = tmp_path/"demo.db"
    main(["--db",str(path),"seed-demo"])
    assert path.exists()


def test_hanging_indent():
    assert wrap_lines(["A. alpha beta gamma"],12) == ["A. alpha","   beta","   gamma"]

def test_paragraphs():
    assert wrap_lines(["one\n\ntwo"],12) == ["one","","two"]


def test_feedback_singular():
    from ham_lme.tui import feedback_lines
    info = dict(status="reinforcing", level=0, levels=4, prior=None,
                failed_cycles=0, max_cycles=2, interval=1, presentations=1, incorrect=1)
    from ham_lme.learn_o_meter import QuestionProgress
    info["symbols"] = "."
    lines = feedback_lines(info, answered=True, progress=QuestionProgress(1, True, False, 0, 1))
    assert "1 intervening question (minimum)" in lines[1]
    assert lines[2] == "History: . 0%"


def test_old_schema_message(tmp_path, capsys):
    import pytest
    from ham_lme.database import connect, MIGRATIONS
    from contextlib import closing
    path = tmp_path / "old.db"
    with closing(connect(path)) as db:
        db.executescript(MIGRATIONS[0] + "PRAGMA user_version=1;")
    with pytest.raises(SystemExit):
        main(["--db",str(path),"resume"])
    assert "Database upgrade required" in capsys.readouterr().err


def test_help_content(monkeypatch):
    from ham_lme import tui
    monkeypatch.setattr(tui, "version", lambda name: "1.0.0")
    lines = tui.help_lines()
    assert "ham-lme 1.0.0" in lines
    assert "MIT License" in lines
    assert tui.CREG in lines
    assert all(heading in lines for heading in tui.HELP_HEADINGS)
    assert "Esc: close Help" in lines


def test_help_preserves_partial_answer(monkeypatch):
    from ham_lme import tui
    from types import SimpleNamespace
    import curses
    q = SimpleNamespace(wording="Question", license_class="T", official_id="T1A01", choices=[(c,c) for c in "ABCD"], figure=None)
    keys = iter([ord("A"), ord("h"), ord("D"), 10, curses.KEY_NPAGE, 27, ord("C"), 17, ord("y")])
    submitted = []
    flashes = []
    class Screen:
        def keypad(self, *a): pass
        def erase(self): pass
        def getmaxyx(self): return (24, 100)
        def addstr(self, *a): pass
        def addnstr(self, *a):
            if a[2] == "Esc close" and len(a) == 5:
                flashes.append(a[4])
        def timeout(self, *a): pass
        def move(self, *a): pass
        def refresh(self): pass
        def getch(self): return next(keys)
    monkeypatch.setattr(curses, "has_colors", lambda: False)
    monkeypatch.setattr(tui, "version", lambda name: "1.0.0")
    monkeypatch.setattr(tui, "next_question", lambda *a: (0,q))
    monkeypatch.setattr(tui, "session_status", lambda *a: {"answered":0,"total":1})
    monkeypatch.setattr(tui, "load_attempts", lambda *a: [])
    monkeypatch.setattr(tui, "session_statistics", lambda *a: {"overall":{"correct":0,"total":0,"mastered":0},"classes":{}})
    monkeypatch.setattr(tui, "mastery_report", lambda *a: None)
    monkeypatch.setattr(tui, "submit", lambda *a: submitted.append(a[3]))
    tui._run(Screen(), None, 1, instant=True)
    assert submitted == ["AC"]
    assert flashes and all(a & curses.A_REVERSE for a in flashes)


def test_pause_screen_ignores_keys_and_restores_timeout(monkeypatch):
    from ham_lme import tui
    import curses
    times = iter([0,0,1,6,7,8])
    monkeypatch.setattr(tui.time, "monotonic", lambda: next(times))
    monkeypatch.setattr(curses, "curs_set", lambda n: 1)
    monkeypatch.setattr(tui.random, "randint", lambda a,b: a)
    class Screen:
        def __init__(self):
            self.keys = iter([ord("q"),ord("A"),-1,27])
            self.timeouts = []
            self.frames = []
        def timeout(self,n): self.timeouts.append(n)
        def getmaxyx(self): return (24,80)
        def erase(self): self.frames.append([])
        def addnstr(self,y,x,line,n): self.frames[-1].append((y,x,line))
        def refresh(self): pass
        def getch(self): return next(self.keys)
    screen = Screen()
    assert tui.pause_screen(screen) == 8
    assert screen.timeouts == [100,-1]
    assert len(screen.frames) == 2
    assert screen.frames[0] != screen.frames[1]
    assert all([line for y,x,line in frame] == ["ham-lme","Space or Esc to resume"] for frame in screen.frames)


def test_mastery_toggle_preserves_entry_and_initial_preference(monkeypatch):
    from ham_lme import tui
    from types import SimpleNamespace
    import curses
    q = SimpleNamespace(wording="Question", license_class="T", official_id="T1A01", choices=[(c,c) for c in "ABCD"], figure=None)
    for initial in (False, True):
        keys = iter([ord("A"), ord("m"), ord("m"), ord("C"), 17, ord("y")])
        submitted, frames = [], []
        class Screen:
            def keypad(self,*a): pass
            def erase(self): frames.append([])
            def getmaxyx(self): return (30,100)
            def addstr(self,*a): pass
            def addnstr(self,y,x,line,*a): frames[-1].append(line)
            def move(self,*a): pass
            def refresh(self): pass
            def getch(self): return next(keys)
        monkeypatch.setattr(curses,"has_colors",lambda: False)
        monkeypatch.setattr(tui,"next_question",lambda *a: (0,q))
        monkeypatch.setattr(tui,"session_status",lambda *a: {"answered":0,"total":1})
        monkeypatch.setattr(tui,"load_attempts",lambda *a: [])
        monkeypatch.setattr(tui,"session_statistics",lambda *a: {"overall":{"correct":0,"total":0,"mastered":0},"classes":{}})
        monkeypatch.setattr(tui,"mastery_report",lambda *a: {"population":1,"mastered":0})
        monkeypatch.setattr(tui,"mastery_lines",lambda *a: [])
        monkeypatch.setattr(tui,"question_feedback",lambda *a,**kw: {})
        monkeypatch.setattr(tui,"feedback_lines",lambda *a,**kw: ["ACTIVE MASTERY DETAIL"])
        monkeypatch.setattr(tui,"submit",lambda *a: submitted.append(a[3]))
        tui._run(Screen(),None,1,instant=True,show_active_mastery=initial)
        assert submitted == ["AC"]
        assert ["ACTIVE MASTERY DETAIL" in frame for frame in frames[:4]] == [initial,initial,not initial,initial]


def test_active_mastery_config_applies_only_without_explicit_preference(monkeypatch):
    from unittest.mock import MagicMock
    from ham_lme import tui
    from ham_lme.config import Config
    monkeypatch.setattr(tui, "load_config", lambda: Config(show_active_mastery=True))
    monkeypatch.setattr(tui, "session_checkpoint", lambda *a: None)
    monkeypatch.setattr(tui, "DesktopViewer", MagicMock())
    monkeypatch.setattr(tui, "FigureManager", MagicMock())
    calls = []
    def wrapper(fn, *args):
        assert fn is tui._run
        calls.append(args[5])
    monkeypatch.setattr(tui.curses, "wrapper", wrapper)
    tui.run(None, 1)
    tui.run(None, 1, show_active_mastery=False)
    assert calls == [True, False]
