"""Practice learner navigation, keyboard delivery, timing and security boundaries."""
from contextlib import closing
from dataclasses import asdict
import curses

import pytest

from ham_lme import menu, practice_menu as ui, practice_session as practice
from ham_lme import practice_definition as definitions, program_scope, session
from ham_lme.answer_formats import ChoiceResponse, SINGLE_CHOICE, MULTIPLE_SELECTION
from ham_lme.catalog import eligible_question_ids
from ham_lme.database import connect
from ham_lme.learning_context import read_context
from ham_lme.menu_commands import QuitApplication
from ham_lme.pool_ingest import Assignment, ChoiceQuestionRecord, SourceRevision, install_revision
from ham_lme.scoped_learning import create_scoped_session

Q=ChoiceQuestionRecord("q1","1","True?",(("private-correct-id","Yes"),("no","No")),
                       SINGLE_CHOICE,("private-correct-id",),"p1",False)
Q2=ChoiceQuestionRecord("q2","1","Select all",(("a","One"),("b","Two"),("c","Three")),
                        MULTIPLE_SELECTION,("a","c"),"p2",False)
DAY="2026-12-10"


@pytest.fixture
def fixture(sample_db):
    program_scope.create_program(sample_db,"math","Mathematics",(("alpha","Alpha"),))
    install_revision(sample_db,SourceRevision("practice-delivery","1","fixture",(Q,Q2),
        effective_from="2020-01-01"),b"fixture",assignments=(Assignment("math","alpha"),))
    with closing(connect(sample_db)) as db:
        ids=eligible_question_ids(db,"math",("alpha",),as_of=DAY)
    program_scope.select_program(sample_db,"math")
    return sample_db,ids


def define(path,ids,**options):
    return definitions.create_definition(path,"math",("alpha",),"Practice test",fixed_ids=ids,**options)


class Screen:
    encoding="utf-8"
    def __init__(self,keys,width=90):
        self.keys=iter(keys)
        self.width=width
        self.frames=[]
        self.timeouts=[]
    def keypad(self,*args): pass
    def timeout(self,n): self.timeouts.append(n)
    def getmaxyx(self): return 24,self.width
    def erase(self): self.frames.append([])
    def addnstr(self,y,x,text,n,*args):
        assert 0<=y<24 and 0<=x and x+len(text[:n])<=self.width-1
        self.frames[-1].append(text[:n])
    def refresh(self): pass
    def get_wch(self):
        key=next(self.keys)
        if callable(key):
            return key()
        return key


def test_learner_menu_route_and_category_dispatch(fixture,monkeypatch):
    path,ids=fixture
    did=define(path,ids)
    steps=iter(["practice","practice-take","quit"])
    def select(screen,p,navigation):
        return menu.select_action(screen,p,navigation)
    picks=iter([str(did),"start"])
    monkeypatch.setattr(menu,"choose",lambda *a,**kw:next(steps))
    monkeypatch.setattr(ui,"choose",lambda *a,**kw:next(picks))
    monkeypatch.setattr(ui,"show_report",lambda *a,**kw:True)
    calls=[]
    monkeypatch.setattr(menu,"interactive_wrapper",lambda fn,*a:fn(None,*a))
    monkeypatch.setattr(ui,"run",lambda screen,path,sid,resumed:calls.append((sid,resumed)))
    monkeypatch.setattr(menu,"run",lambda *a,**kw:pytest.fail("Learning TUI invoked"))
    menu.launch(path)
    assert len(calls)==1 and calls[0][1] is False
    assert practice.list_sittings(path)[0]["id"]==calls[0][0]
    assert session.list_sessions(path)==[]


def test_take_only_active_program_and_permitted_options(fixture,monkeypatch):
    path,ids=fixture
    did=define(path,ids,allow_overrides=("shuffle_answers","time_limit_seconds"))
    definitions.create_definition(path,"amateur-radio",("T",),"Other program",
                                  count=1,synthetic=True,as_of=DAY)
    choices=iter([str(did),"yes","custom","start"])
    seen=[]
    def choose(screen,title,items,**kw):
        seen.append((title,items))
        return next(choices)
    monkeypatch.setattr(ui,"choose",choose)
    monkeypatch.setattr(ui,"show_report",lambda *a,**kw:True)
    monkeypatch.setattr(ui,"_number_prompt",lambda *a,**kw:(True,60))
    sid,opts=ui.execute(None,path,"practice-take",context=read_context(path))
    s=practice.status(path,sid)
    assert opts=={"practice":True}
    assert not s["shuffle_questions"] and s["shuffle_answers"] and s["time_limit_seconds"]==60
    assert [i.key for i in seen[0][1]]==[str(did)]
    assert not any(title=="Practice | Shuffle questions" for title,_ in seen)


@pytest.mark.parametrize("step",["pick","options","review","confirm"])
def test_cancel_take_does_not_launch(fixture,monkeypatch,step):
    path,ids=fixture
    did=define(path,ids,allow_overrides=("shuffle_answers",))
    answers=iter([None if step=="pick" else str(did),None if step=="options" else "no","cancel"])
    monkeypatch.setattr(ui,"choose",lambda *a,**kw:next(answers))
    monkeypatch.setattr(ui,"show_report",lambda *a,**kw:step!="review")
    assert ui.execute(None,path,"practice-take",context=read_context(path)) is None
    assert practice.list_sittings(path)==[]


@pytest.mark.parametrize("value,count,kind",[
    ("",3,SINGLE_CHOICE),("1-C",3,SINGLE_CHOICE),("1,2",3,SINGLE_CHOICE),
    ("0",3,SINGLE_CHOICE),("4",3,SINGLE_CHOICE),("1,1",3,MULTIPLE_SELECTION),
    ("1,",3,MULTIPLE_SELECTION),("١",3,SINGLE_CHOICE),("1; DROP TABLE",3,SINGLE_CHOICE),
    ("9"*10000,3,SINGLE_CHOICE),
])
def test_response_rejects_invalid_or_confidence_tokens(value,count,kind):
    with pytest.raises(ValueError):
        ui.parse_response(value,count,kind)


def test_numbered_response_handles_multiple_digits():
    assert ui.parse_response("12, 3",20,MULTIPLE_SELECTION)==ChoiceResponse((12,3))


@pytest.mark.parametrize("width",[32,90])
def test_keyboard_answers_and_completion_summary(fixture,monkeypatch,width):
    path,ids=fixture
    sid=practice.start(path,define(path,ids))
    reports=[]
    monkeypatch.setattr(ui,"show_report",lambda screen,title,lines,**kw:reports.append(lines))
    screen=Screen(["1","\n","1",",","3","\n"],width)
    ui.run(screen,path,sid)
    assert screen.timeouts==[250,-1]
    r=practice.results(path,sid)
    assert r["correct"]==2 and r["questions"]==("correct","correct")
    assert all(a.confidence is None for a in practice.load_attempts(path,sid))
    assert "Score: 2/2 (100.0%)" in reports[0]
    rendered=str(screen.frames)
    assert "private-correct-id" not in rendered
    assert "mastery" not in rendered.lower()
    assert "CREG" not in rendered
    assert "Untimed" in rendered


def test_leave_and_resume_same_snapshot_across_program_switch(fixture,monkeypatch):
    path,ids=fixture
    sid=practice.start(path,define(path,ids))
    screen=Screen(["1","\n","\x1b"])
    ui.run(screen,path,sid)
    assert screen.timeouts[-1]==-1
    assert practice.status(path,sid)["answered"]==1
    pending=practice.learner_question(path,sid)
    program_scope.select_program(path,"amateur-radio")
    monkeypatch.setattr(ui,"choose",lambda *a,**kw:str(sid))
    assert ui.execute(None,path,"practice-resume",context=read_context(path))==(sid,{"practice":True,"resumed":True})
    assert practice.learner_question(path,sid)==pending
    monkeypatch.setattr(ui,"show_report",lambda *a,**kw:False)
    ui.run(Screen(["1",",","3","\n"]),path,sid,True)
    assert practice.results(path,sid)["correct"]==2
    with closing(connect(path)) as db:
        assert [r[0] for r in db.execute("SELECT timing_quality FROM attempt WHERE session_id=? ORDER BY position",(sid,))]==["measured","interrupted"]


def test_countdown_expires_while_waiting_for_input(fixture,monkeypatch):
    path,ids=fixture
    clock=[1000.]
    monkeypatch.setattr(practice,"_now",lambda:clock[0])
    sid=practice.start(path,define(path,ids,time_limit_seconds=10))
    def expire():
        clock[0]=1010.
        raise curses.error("no input")
    reports=[]
    monkeypatch.setattr(ui,"show_report",lambda screen,title,lines,**kw:reports.append(lines))
    screen=Screen(["1","\n",expire])
    ui.run(screen,path,sid)
    r=practice.results(path,sid)
    assert r["outcome"]=="expired" and r["correct"]==1 and r["unanswered"]==1
    assert "Time 00:10" in str(screen.frames)
    assert "Score: 1/2 (50.0%)" in reports[0]
    assert len(practice.load_attempts(path,sid))==1


@pytest.mark.parametrize("keys",[["\x11","y"],[":","q","!","\n"]])
def test_quit_preserves_sitting_and_restores_timeout(fixture,keys):
    path,ids=fixture
    sid=practice.start(path,define(path,ids))
    screen=Screen(keys)
    with pytest.raises(QuitApplication):
        ui.run(screen,path,sid)
    assert screen.timeouts[-1]==-1 and not practice.status(path,sid)["completed"]
    assert practice.load_attempts(path,sid)==[]


def test_no_key_in_public_question_or_live_results(fixture):
    path,ids=fixture
    sid=practice.start(path,define(path,ids))
    pos,q=practice.learner_question(path,sid)
    assert set(asdict(q))=={"id","wording","choices","kind","figure"}
    assert q.choices==("Yes","No")
    practice.submit(path,sid,pos,ChoiceResponse((1,)),1)
    with pytest.raises(ValueError,match="only after completion"):
        practice.results(path,sid)
    assert "correct" not in practice.list_sittings(path)[0]


@pytest.mark.parametrize("response",[(1,),(2,)])
def test_overlap_rejection_is_not_correctness_oracle(fixture,response):
    path,ids=fixture
    sid=practice.start(path,define(path,ids))
    learning=create_scoped_session(path,2,("alpha",),program_code="math",as_of=DAY,adaptive=True)
    with pytest.raises(ValueError,match="overlapping unfinished adaptive Learning"):
        practice.submit(path,sid,0,ChoiceResponse(response),1)
    assert practice.load_attempts(path,sid)==[]
    session.discard_session(path,learning)


def test_results_history_materializes_expiry_and_remains_global(fixture,monkeypatch):
    path,ids=fixture
    clock=[1000.]
    monkeypatch.setattr(practice,"_now",lambda:clock[0])
    sid=practice.start(path,define(path,ids,time_limit_seconds=1))
    clock[0]=1001.
    program_scope.select_program(path,"amateur-radio")
    rows=practice.list_sittings(path)
    assert rows[0]["completed_at"] is not None and rows[0]["program_code"]=="math"
    monkeypatch.setattr(ui,"choose",lambda *a,**kw:str(sid))
    calls=[]
    monkeypatch.setattr(ui,"show_results",lambda screen,path,sid:calls.append(sid))
    assert ui.execute(None,path,"practice-results",context=read_context(path)) is None
    assert calls==[sid] and practice.results(path,sid)["unanswered"]==2


def test_display_sanitizes_terminal_control_characters():
    assert ui._text("text\x1b[2J\u202e\nnext")=="text [2J \nnext"


def test_figure_viewer_lifecycle_and_deadline(fixture,monkeypatch):
    from dataclasses import replace
    path,ids=fixture
    clock=[1000.]
    monkeypatch.setattr(practice,"_now",lambda:clock[0])
    sid=practice.start(path,define(path,ids,time_limit_seconds=10))
    original=practice.learner_question
    def question(path,sid):
        pending=original(path,sid)
        return (pending[0],replace(pending[1],figure="T1")) if pending else None
    monkeypatch.setattr(practice,"learner_question",question)
    calls=[]
    class Backend:
        def __enter__(self): return self
        def __exit__(self,*args): calls.append("backend closed")
        def check_available(self): calls.append("checked")
    class Figures:
        def __init__(self,backend): pass
        def __enter__(self): return self
        def __exit__(self,*args): self.close_all()
        def close_all(self): calls.append("figures closed")
        def show(self,path,q):
            assert q.id==ids[0] and q.figure=="T1"
            assert not hasattr(q,"key")
            calls.append("shown")
            clock[0]=1010.
    monkeypatch.setattr(ui,"DesktopViewer",Backend)
    monkeypatch.setattr(ui,"FigureManager",Figures)
    monkeypatch.setattr(ui,"show_report",lambda *a,**kw:False)
    ui.run(Screen([curses.KEY_F2]),path,sid)
    assert calls[:2]==["checked","shown"] and calls[-1]=="backend closed"
    assert practice.results(path,sid)["outcome"]=="expired"
    assert practice.load_attempts(path,sid)==[]
