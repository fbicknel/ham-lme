"""Real database program selection, Learning creation and history navigation."""
import json

import pytest

from ham_lme import cli, menu, program_menu, program_scope
from ham_lme.learning_context import read_context
from ham_lme.pool_ingest import Assignment, ChoiceQuestionRecord, SourceRevision, install_revision
from ham_lme.answer_formats import SINGLE_CHOICE
from ham_lme.session import list_sessions, next_question
from ham_lme.session_scope import examination_scope
from ham_lme.question_presentation import SessionChoice


@pytest.fixture
def db(sample_db):
    program_scope.create_program(sample_db,"security","Security",(("alpha","Alpha"),("beta","Beta")))
    source=SourceRevision("fixture-ui","1","fixture",(
        ChoiceQuestionRecord("q1","1","True?",(("yes","Yes"),("no","No")),SINGLE_CHOICE,("yes",),"page 1"),
        ChoiceQuestionRecord("q2","1","False?",(("yes","Yes"),("no","No")),SINGLE_CHOICE,("no",),"page 2")),
        effective_from="2020-01-01")
    install_revision(sample_db,source,b"fixture",assignments=(
        Assignment("security","alpha"),Assignment("security","beta")))
    return sample_db


def test_settings_preview_and_select_program(db,monkeypatch):
    frames=[]
    root=menu.navigation_menu("main",read_context(db))
    answers=iter(["program","security"])
    def choose(screen,title,items,**kwargs):
        frames.append((title,items,kwargs))
        return next(answers)
    monkeypatch.setattr(program_menu,"choose",choose)
    menu.execute_action(None,db,"settings",context=read_context(db))
    assert read_context(db).program_code=="security"
    assert frames[0][0]=="Settings" and frames[0][2]["ancestor_panels"][0].title==root[0]
    assert frames[0][2]["child_panels"]["program"].initial_key=="amateur-radio"
    assert frames[1][2]["ancestor_panels"][-1].initial_key=="program"
    assert program_menu.settings_panel(read_context(db)).items[0].label=="Active program: Security >"


def test_cancel_program_selection_preserves_preference(db,monkeypatch):
    answers=iter(["program",None,None])
    monkeypatch.setattr(program_menu,"choose",lambda *a,**kw:next(answers))
    program_menu.edit_settings(None,db)
    assert read_context(db).program_code=="amateur-radio"


@pytest.mark.parametrize("multi",[False,True])
def test_menu_create_scoped_learning(db,monkeypatch,multi):
    program_scope.select_program(db,"security")
    program_scope.set_multi_qualification(db,"security",multi)
    selections=[]
    def choose(screen,title,items,**kwargs):
        selections.append((title,items,kwargs))
        return ("alpha","beta") if multi and title=="Select qualifications" else "alpha" if title=="Select qualification" else "conventional"
    monkeypatch.setattr(menu,"choose",choose)
    monkeypatch.setattr(menu,"edit_form",lambda *a:("start",dict(name="Study",count="2",minutes="",
        instant=True,active_right=False,show_active_mastery=False)))
    sid,options=menu.execute_action(None,db,"configure",context=read_context(db))
    assert options["new_examination"]
    assert selections[0][2].get("multiple",False)==multi
    scope=examination_scope(db,sid)
    assert scope["program"]=="security"
    assert scope["qualifications"]==(["alpha","beta"] if multi else ["alpha"])
    assert isinstance(next_question(db,sid)[1],SessionChoice)


def test_active_menu_preview_matches_execution(db,monkeypatch):
    program_scope.select_program(db,"security")
    seen=[]
    answers=iter(["new",None,"quit"])
    def choose(screen,title,items,**kwargs):
        seen.append((title,items,kwargs))
        return next(answers)
    monkeypatch.setattr(menu,"choose",choose)
    menu.select_action(None,db)
    assert seen[0][2]["child_panels"]["new"].items==seen[1][1]
    assert "Security" in seen[0][0]
    assert not next(i for i in seen[1][1] if i.key=="subset").enabled
    assert next(i for i in seen[1][1] if i.key=="configure").enabled


def test_empty_program_notice(db,monkeypatch):
    program_scope.create_program(db,"empty","Empty")
    program_scope.select_program(db,"empty")
    calls=[]
    monkeypatch.setattr(menu,"choose",lambda screen,title,*a,**kw:calls.append(title))
    assert menu.execute_action(None,db,"configure",context=read_context(db)) is None
    assert "No currently eligible questions for Empty" in calls[0]
    assert list_sessions(db)==[]


def test_coverage_single_qualification_policy(db,monkeypatch):
    program_scope.select_program(db,"security")
    calls=[]
    def choose(screen,title,items,**kwargs):
        assert not items[0].enabled
        assert [i.key for i in items]==["total","qualification:alpha","qualification:beta"]
        return "qualification:beta"
    monkeypatch.setattr(menu,"choose",choose)
    monkeypatch.setattr(menu,"new_exam",lambda *a,**kw:calls.append(kw) or (7,{}))
    assert menu.execute_action(None,db,"coverage",context=read_context(db))==(7,{})
    assert calls[0]["pools"]==("beta",) and calls[0]["context"].program_code=="security"


def test_cli_program_select_create_and_global_history(db,monkeypatch,capsys):
    prefix=["--db",str(db)]
    launched=[]
    monkeypatch.setattr(cli,"run",lambda path,sid,**kw:launched.append(sid))
    cli.main(prefix+["program","select","security"])
    cli.main(prefix+["exam","--qualifications","alpha","--questions","2"])
    generic=launched[-1]
    assert examination_scope(db,generic)["program"]=="security"
    assert read_context(db).program_code=="security"
    cli.main(prefix+["exam","--program","amateur-radio","--classes","T","--synthetic","--questions","1"])
    radio=launched[-1]
    assert examination_scope(db,radio)["program"]=="amateur-radio"
    assert read_context(db).program_code=="security"
    cli.main(prefix+["resume",str(radio)])
    assert launched[-1]==radio
    capsys.readouterr()
    cli.main(prefix+["list","--json","--program","security"])
    assert [r["id"] for r in json.loads(capsys.readouterr().out)]==[generic]
    cli.main(prefix+["list","--json"])
    assert {r["id"] for r in json.loads(capsys.readouterr().out)}=={generic,radio}


@pytest.mark.parametrize("flags",[[],["--qualifications","alpha,beta"],["--classes","T"],
                                 ["--qualifications","unknown"],["--qualifications","alpha,alpha"]])
def test_cli_invalid_active_scope_no_session(db,monkeypatch,flags):
    program_scope.select_program(db,"security")
    monkeypatch.setattr(cli,"run",lambda *a,**kw:pytest.fail("launched invalid examination"))
    with pytest.raises(SystemExit) as e:
        cli.main(["--db",str(db),"exam","--questions","1",*flags])
    assert e.value.code==2 and list_sessions(db)==[]


def test_cli_multi_default_and_shared_union(db,monkeypatch):
    program_scope.select_program(db,"security")
    program_scope.set_multi_qualification(db,"security",True)
    monkeypatch.setattr(cli,"run",lambda *a,**kw:None)
    cli.main(["--db",str(db),"exam","--questions","2"])
    sid=list_sessions(db)[0]["id"]
    scope=examination_scope(db,sid)
    assert scope["qualifications"]==["alpha","beta"]
    assert scope["memberships"]["alpha"]==scope["memberships"]["beta"]
    assert len(scope["memberships"]["alpha"])==2


@pytest.mark.parametrize("action",["subset","start-managed","new-group"])
def test_radio_only_creation_guard(db,action):
    program_scope.select_program(db,"security")
    with pytest.raises(ValueError,match="Radio-specific"):
        menu.execute_action(None,db,action,context=read_context(db))
    assert list_sessions(db)==[]


@pytest.mark.parametrize("width",[40,180])
def test_real_settings_keyboard_switch_and_return(db,monkeypatch,width):
    from ham_lme import selector
    from ham_lme.appearance import Appearance
    appearance=Appearance(layout="cascading")
    monkeypatch.setattr(selector,"menu_appearance",lambda:appearance)
    monkeypatch.setattr(menu,"menu_appearance",lambda:appearance)
    monkeypatch.setattr(program_menu,"menu_appearance",lambda:appearance)
    class Screen:
        encoding="utf-8"
        def __init__(self):
            # Main Settings -> active program -> Security -> return to main.
            self.keys=iter(["j"]*6+["l","l","j","\n","q"])
            self.frames=[]
        def getmaxyx(self): return 25,width
        def get_wch(self): return next(self.keys)
        def keypad(self,*args): pass
        def erase(self): self.frames.append([])
        def addnstr(self,y,x,text,n,*args):
            assert 0<=y<25 and x+len(text[:n])<=width-1
            self.frames[-1].append(text[:n])
        def refresh(self): pass
    screen=Screen()
    assert menu.select_action(screen,db) is None
    assert read_context(db).program_code=="security"
    assert any("Security" in line for frame in screen.frames for line in frame)


def test_recommended_interval_save_and_cancel(db, monkeypatch, tmp_path):
    from ham_lme.recommended_settings import start_coverage
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    config = tmp_path / "ham-lme" / "config.yaml"
    config.parent.mkdir(exist_ok=True)
    config.write_text("# keep this comment\nmastery:\n  backoff: [2, 4]\n")
    original = config.read_bytes()
    answers = iter(["interval", "6", "interval", None, "back"])
    selected = []

    def choose(screen, title, items, **kwargs):
        if title == "Settings":
            selected.append(kwargs["child_panels"]["interval"].initial_key)
        else:
            assert kwargs["ancestor_panels"][-1].initial_key == "interval"
        return next(answers)

    monkeypatch.setattr(program_menu, "choose", choose)
    program_menu.edit_settings(None, db)
    assert selected == ["8", "6", "6"]
    assert start_coverage().interval == 6
    assert config.read_bytes() == original


def test_recommended_starts_directly_in_selected_scope(db, monkeypatch, tmp_path):
    from ham_lme.recommended_settings import save_interval
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    save_interval(6)
    program_scope.select_program(db, "security")
    def choose(screen, title, items, **kwargs):
        key = "alpha" if title == "Select qualification" else "recommended"
        assert any(i.key == key and i.enabled for i in items)
        return key
    monkeypatch.setattr(menu, "choose", choose)
    sid, options = menu.execute_action(None, db, "configure", context=read_context(db))
    assert options["new_examination"]
    assert examination_scope(db, sid)["qualifications"] == ["alpha"]
    assert isinstance(next_question(db, sid)[1], SessionChoice)
    from contextlib import closing
    from ham_lme.database import connect
    with closing(connect(db)) as conn:
        raw = conn.execute("SELECT selection_telemetry FROM exam_session WHERE id=?", (sid,)).fetchone()[0]
        assert json.loads(raw)["recommended_interval"] == 6


@pytest.mark.parametrize("vim", [True, False])
def test_configure_keyboard_round_trip(db, tmp_path, monkeypatch, vim):
    import curses
    from ham_lme import selector
    from ham_lme.appearance import Appearance

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr(selector, "menu_appearance", lambda: Appearance(layout="cascading"))
    program_scope.select_program(db, "security")
    program_scope.set_multi_qualification(db, "security", True)
    right, left = ("l", "h") if vim else (curses.KEY_RIGHT, curses.KEY_LEFT)
    # Main -> New -> Configure. Remove alpha, continue, back up and repeat.
    keys = iter([right, right, " ", "j", "j", right, left, "j", "j", right,
                 curses.KEY_NPAGE, right, left, left, left, "q"])
    frames = []

    class Terminal:
        encoding = "utf-8"
        def getmaxyx(self): return 24, 100
        def get_wch(self): return next(keys)
        def keypad(self, *args): pass
        def refresh(self): pass
        def erase(self): frames.append([])
        def addnstr(self, y, x, text, n, *args): frames[-1].append(text[:n])

    assert menu.select_action(Terminal(), db) is None
    assert list_sessions(db) == []  # Right on Recommended must not launch.
    snapshots = ["".join(frame) for frame in frames]
    assert sum("Select examination type" in f and "Recommended Learning" in f for f in snapshots) >= 2
    checks = [f for f in snapshots if "Select qualifications" in f]
    assert "1 selected" in checks[-1]
    assert "[ ]   Alpha" in checks[-1] and "[x]   Beta" in checks[-1]
    assert next(keys, None) is None


def test_focus_keyboard_and_resume(db, tmp_path, monkeypatch):
    from ham_lme import focus
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    program_scope.select_program(db, "security")
    program_scope.set_multi_qualification(db, "security", True)

    class Terminal:
        encoding = "utf-8"
        def __init__(self, keys):
            self.keys = iter(keys)
            self.frames = []
        def getmaxyx(self): return 25, 100
        def get_wch(self): return next(self.keys)
        def keypad(self, *args): pass
        def refresh(self): pass
        def erase(self): self.frames.append([])
        def addnstr(self, y, x, text, n, *args): self.frames[-1].append(text[:n])

    # Both qualifications share the same two questions.
    screen = Terminal(["F", "j", "j", "l", "j", "\n"])
    sid, options = menu.select_action(screen, db)
    assert options["new_examination"]
    assert "New  2" in "".join(screen.frames[-1])
    saved = focus.latest(db, read_context(db))
    assert (saved.sid, saved.mode, saved.codes) == (sid, "new", ("alpha", "beta"))
    pending = next_question(db, sid)
    # Cancel a changed selection, visit Practice, then continue.
    screen = Terminal(["F", " ", "\n", "h", "h", "P", "h", "L"])
    resumed, options = menu.select_action(screen, db)
    assert resumed == sid and not options.get("new_examination")
    assert next_question(db, resumed) == pending
    assert len(list_sessions(db)) == 1
    assert any("Take Practice Exam" in "".join(lines) for lines in screen.frames)
    assert focus.latest(db, read_context(db)) == saved
    assert focus.latest(db, read_context(db, "amateur-radio")) is None


@pytest.mark.parametrize("mode", ["recommended", "all", "new"])
def test_first_learn_opens_focus_without_setup_form(db, monkeypatch, tmp_path, mode):
    from ham_lme import focus
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    program_scope.select_program(db, "security")
    def pick(screen, title, items, **kwargs):
        if title == "Select qualification":
            return "alpha"
        assert title == "Focus | alpha"
        assert [i.key for i in items if i.enabled] == ["recommended", "new", "all"]
        return mode
    monkeypatch.setattr(menu, "choose", pick)
    context = read_context(db)
    sid, options = menu.execute_action(None, db, "learn", context=context)
    assert options["new_examination"] and next_question(db, sid)
    assert focus.latest(db, context).mode == mode
