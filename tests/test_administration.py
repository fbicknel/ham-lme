"""Local administrator namespace, catalog identity and source assignment lifecycle."""
from contextlib import closing
from dataclasses import replace
import json

import pytest

from ham_lme import admin_menu, catalog_admin, cli, menu, program_scope
from ham_lme.catalog import eligible_question_ids
from ham_lme.database import connect
from ham_lme.learning_context import read_context
from ham_lme.pool_ingest import Assignment, QuestionRecord, SourceRevision, install_revision, pending_new_questions
from ham_lme.scoped_learning import create_scoped_session
from ham_lme.session_scope import examination_scope
from ham_lme.session import list_sessions

Q=QuestionRecord("q1","1","One?",tuple((c,c) for c in "ABCD"),"A","page 1")
Q2=replace(Q,source_question="q2",wording="Two?")
Q3=replace(Q,source_question="q3",wording="Three?")
DAY="2026-12-10"
P=SourceRevision("local-fixture","1","fixture",(Q,Q2),divisible=True,effective_from="2020-01-01")


@pytest.fixture
def admin_db(sample_db):
    program_scope.create_program(sample_db,"security","Security",(("alpha","Alpha"),))
    pid=install_revision(sample_db,P,b"fixture")
    with closing(connect(sample_db)) as db:
        source_id=db.execute("SELECT source_id FROM pool WHERE id=?",(pid,)).fetchone()[0]
    return sample_db,source_id


def ids(path,code="alpha"):
    with closing(connect(path)) as db:
        return eligible_question_ids(db,"security",(code,),as_of=DAY)


def test_admin_menu_separate_from_learner_and_preview(admin_db,monkeypatch):
    path,_=admin_db
    seen=[]
    answers=iter(["administration","admin-programs","admin-program-create",None,None,"quit"])
    def choose(screen,title,items,**kwargs):
        seen.append((title,items,kwargs))
        return next(answers)
    calls=[]
    monkeypatch.setattr(menu,"choose",choose)
    monkeypatch.setattr(admin_menu,"execute",lambda screen,path,action:calls.append(action))
    menu.select_action(None,path)
    assert calls==["admin-program-create"]
    assert seen[0][2]["child_panels"]["administration"].items==seen[1][1]
    assert seen[1][2]["child_panels"]["admin-programs"].items==seen[2][1]
    assert [p.title for p in seen[2][2]["ancestor_panels"]]==[seen[0][0],"Administration"]
    assert not any(i.key.startswith("admin-") for i in seen[0][1])
    assert list_sessions(path)==[]


@pytest.mark.parametrize("confirm",[False,True])
def test_admin_create_program_confirmation(admin_db,monkeypatch,confirm):
    path,_=admin_db
    values=iter(["math","Mathematics"])
    monkeypatch.setattr(admin_menu,"edit_text",lambda *a:next(values))
    answers=iter(["single","confirm" if confirm else "cancel","back"])
    monkeypatch.setattr(admin_menu,"choose",lambda *a,**kw:next(answers))
    admin_menu.execute(None,path,"admin-program-create")
    programs={p["code"]:p for p in catalog_admin.programs(path)}
    assert ("math" in programs)==confirm
    if confirm:
        assert programs["math"]["qualifications"]==[]
        assert not programs["math"]["multi_qualification"]
    assert read_context(path).program_code=="amateur-radio"


def test_add_qualification_and_label_edits_preserve_scope(admin_db):
    path,sid=admin_db
    from ham_lme.pool_ingest import assign_source
    assign_source(path,sid,Assignment("security","alpha"))
    exam=create_scoped_session(path,1,("alpha",),program_code="security",as_of=DAY)
    before=examination_scope(path,exam)
    beta=program_scope.add_qualification(path,"security","beta","Beta")
    assert beta.ordinal==1 and ids(path,"beta")==()
    program_scope.rename_program(path,"security","Security studies")
    program_scope.rename_qualification(path,"security","alpha","Alpha revised")
    program_scope.set_multi_qualification(path,"security",True)
    report=next(p for p in catalog_admin.programs(path) if p["code"]=="security")
    assert report["label"]=="Security studies" and report["multi_qualification"]
    assert [(q["code"],q["label"]) for q in report["qualifications"]]==[("alpha","Alpha revised"),("beta","Beta")]
    assert examination_scope(path,exam)==before
    assert ids(path)==tuple(before["memberships"]["alpha"])


@pytest.mark.parametrize("program,code,label",[("missing","beta","Beta"),("security","alpha","Duplicate"),
    ("security"," beta","Beta"),("security","beta"," "),("security","","Beta")])
def test_invalid_add_is_atomic(admin_db,program,code,label):
    path,_=admin_db
    before=catalog_admin.programs(path)
    with pytest.raises(ValueError):
        program_scope.add_qualification(path,program,code,label)
    assert catalog_admin.programs(path)==before


def test_source_inventory_and_current_membership(admin_db):
    path,sid=admin_db
    before=path.read_bytes()
    report=catalog_admin.source_details(path,sid,as_of=DAY)
    assert report["namespace"]=="local-fixture" and report["divisible"]
    assert report["current_publication"]["revision"]=="1"
    assert len(report["current_publication"]["source_checksum"])==64
    assert [q["source_question"] for q in report["selectable_questions"]]==["q1","q2"]
    assert report["qualification_assignments"]==[]
    assert path.read_bytes()==before
    radio=[s for s in catalog_admin.sources(path) if s["namespace"]=="ncvec:T"]
    assert {s["kind"] for s in radio}=={"official","synthetic"}
    assert not any(s["divisible"] for s in radio)
    future=replace(P,revision="2",effective_from="2026-12-01",effective_to="2026-12-05")
    install_revision(path,future,b"expired")
    assert catalog_admin.source_details(path,sid,as_of=DAY)["current_publication"] is None
    assert ids(path)==()


@pytest.mark.parametrize("mode,expected",[("whole",2),("subset",1),("cancel",0)])
def test_source_assignment_menu(admin_db,monkeypatch,mode,expected):
    path,sid=admin_db
    answers=iter([str(sid),"security","alpha",mode if mode!="cancel" else None,
                  *( [("q2",)] if mode=="subset" else []),"confirm","back"])
    monkeypatch.setattr(admin_menu,"choose",lambda *a,**kw:next(answers))
    admin_menu.execute(None,path,"admin-source-assign")
    assert len(ids(path))==expected
    rows=catalog_admin.source_details(path,sid,as_of=DAY)["qualification_assignments"]
    if expected:
        assert rows[0]["mode"]==mode and rows[0]["authority"]=="local"
        assert rows[0]["selected_identities"]==(["q2"] if mode=="subset" else None)
    else:
        assert rows==[]


@pytest.mark.parametrize("decision",["include","leave-out","cancel"])
def test_new_question_review_per_assignment(admin_db,monkeypatch,decision):
    path,sid=admin_db
    from ham_lme.pool_ingest import assign_source
    program_scope.add_qualification(path,"security","beta","Beta")
    a=assign_source(path,sid,Assignment("security","alpha",("q1",)))
    b=assign_source(path,sid,Assignment("security","beta",("q2",)))
    install_revision(path,replace(P,revision="2",questions=(Q,Q2,Q3),effective_from="2026-01-01"),b"new")
    assert [r["assignment_id"] for r in pending_new_questions(path)]==[a,b]
    answers=iter(["0",decision if decision!="cancel" else None,"confirm"])
    monkeypatch.setattr(admin_menu,"choose",lambda *a,**kw:next(answers))
    admin_menu.execute(None,path,"admin-source-review")
    assert len(ids(path))==(2 if decision=="include" else 1)
    assert len(ids(path,"beta"))==1
    assert [r["assignment_id"] for r in pending_new_questions(path)]==([a,b] if decision=="cancel" else [b])


def test_admin_cli_catalog_and_assignment(admin_db,capsys):
    path,sid=admin_db
    prefix=["--db",str(path),"admin"]
    def command(*args):
        cli.main(prefix+list(args))
        return json.loads(capsys.readouterr().out)
    assert command("program","create","math","Math")=={"created":"math"}
    command("qualification","add","math","foundation","Foundation")
    command("qualification","rename","math","foundation","Basics")
    command("program","rename","math","Mathematics")
    command("program","policy","math","multi")
    row=next(p for p in command("program","list") if p["code"]=="math")
    assert row["label"]=="Mathematics" and row["multi_qualification"]
    assert row["qualifications"][0]["label"]=="Basics"
    assert any(s["id"]==sid for s in command("source","list"))
    assert command("source","inspect",str(sid))["namespace"]=="local-fixture"
    a=command("source","assign",str(sid),"math","foundation","--question","q1")["assignment_id"]
    assert command("source","inspect",str(sid))["qualification_assignments"][0]["id"]==a
    install_revision(path,replace(P,revision="2",questions=(Q,Q2,Q3),effective_from="2026-01-01"),b"new")
    assert command("source","pending")[0]["source_question"]=="q3"
    command("source","decide",str(a),"q3","include")
    assert command("source","pending")==[]
    assert read_context(path).program_code=="amateur-radio"


def test_cli_indivisible_subset_rejected(admin_db,capsys):
    path,_=admin_db
    sid=next(s["id"] for s in catalog_admin.sources(path) if s["namespace"]=="ncvec:T" and s["kind"]=="official")
    before=catalog_admin.source_details(path,sid)
    with pytest.raises(SystemExit) as exc:
        cli.main(["--db",str(path),"admin","source","assign",str(sid),"security","alpha","--question","q1"])
    assert exc.value.code==2 and "indivisible" in capsys.readouterr().err
    assert catalog_admin.source_details(path,sid)==before


@pytest.mark.parametrize("width",[72,140])
def test_add_first_qualification_keyboard_workflow(admin_db,monkeypatch,width):
    from ham_lme import selector, form
    from ham_lme.appearance import Appearance
    path,_=admin_db
    program_scope.create_program(path,"empty","Empty program")
    appearance=Appearance(layout="cascading")
    monkeypatch.setattr(selector,"menu_appearance",lambda:appearance)
    monkeypatch.setattr(form,"menu_appearance",lambda:appearance)
    class Screen:
        encoding="utf-8"
        def __init__(self):
            self.keys=iter(["j","\n",*list("base"),"\n",*list("O'Reilly Basics"),"\n",
                            "j","\n","\n"])
            self.frames=[]
        def getmaxyx(self): return 25,width
        def get_wch(self): return next(self.keys)
        def keypad(self,*args): pass
        def erase(self): self.frames.append([])
        def addnstr(self,y,x,text,n,*args): self.frames[-1].append(text[:n])
        def refresh(self): pass
    screen=Screen()
    admin_menu.execute(screen,path,"admin-qualification-add")
    programs={p["code"]:p for p in catalog_admin.programs(path)}
    assert [(q["code"],q["label"]) for q in programs["empty"]["qualifications"]]==[("base","O'Reilly Basics")]
    assert len(programs["security"]["qualifications"])==1
    lines=[line for frame in screen.frames for line in frame]
    assert any("Add qualification | Select parent program" in line for line in lines)
    assert any("Add qualification | Code in Empty program" in line for line in lines)
    assert any("Add qualification | Name in Empty program" in line for line in lines)
    assert any("added to Empty program" in line for line in lines)


@pytest.mark.parametrize("step",["program","code","label","confirm"])
def test_add_qualification_cancel_does_not_mutate(admin_db,monkeypatch,step):
    path,_=admin_db
    before=catalog_admin.programs(path)
    choices=iter([None] if step=="program" else ["security","cancel"])
    values=iter([None] if step=="code" else ["beta",None if step=="label" else "Beta"])
    monkeypatch.setattr(admin_menu,"choose",lambda *a,**kw:next(choices))
    monkeypatch.setattr(admin_menu,"edit_text",lambda *a,**kw:next(values))
    admin_menu.execute(None,path,"admin-qualification-add")
    assert catalog_admin.programs(path)==before
