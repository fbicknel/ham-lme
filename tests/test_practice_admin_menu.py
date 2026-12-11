"""Practice authoring via the administrative terminal workflows."""
from contextlib import closing
import pytest

from ham_lme import admin_menu, menu, practice_admin_menu as ui, practice_definition as definitions
from ham_lme import program_scope
from ham_lme.catalog import eligible_question_ids
from ham_lme.database import connect
from ham_lme.pool_ingest import Assignment, ChoiceQuestionRecord, SourceRevision, install_revision
from ham_lme.session import list_sessions

Q=ChoiceQuestionRecord("q1","1","Question?",(("yes","SECRET KEY"),("no","No")),
                      "single-choice",("yes",),"p1",False)
Q2=ChoiceQuestionRecord("q2","1","Second?",(("yes","Yes"),("no","No")),
                      "single-choice",("no",),"p2",True)


@pytest.fixture
def fixture(sample_db):
    program_scope.create_program(sample_db,"math","Mathematics",(("alpha","Alpha"),("beta","Beta")))
    install_revision(sample_db,SourceRevision("practice-menu","1","fixture",(Q,Q2),
        effective_from="2020-01-01"),b"fixture",assignments=(
            Assignment("math","alpha"),Assignment("math","beta")))
    with closing(connect(sample_db)) as db:
        ids=eligible_question_ids(db,"math",("alpha","beta"),as_of="2026-12-10")
    return sample_db,ids


def test_admin_menu_route(fixture,monkeypatch):
    path,_=fixture
    calls=[]
    answers=iter(["administration","admin-practice","admin-practice-create",None,None,"quit"])
    monkeypatch.setattr(menu,"choose",lambda *a,**kw:next(answers))
    monkeypatch.setattr(ui,"create",lambda screen,path:calls.append(path))
    menu.select_action(None,path)
    assert calls==[path]
    assert not any(i.key.startswith("admin-practice") for i in menu.navigation_menu("main",None)[1])


@pytest.mark.parametrize("kind",["generated","fixed"])
def test_create_definition_from_menu(fixture,monkeypatch,kind):
    path,ids=fixture
    choices=["math",("alpha","beta"),"genuine",kind]
    if kind=="fixed":
        choices.append(tuple(str(i) for i in ids))
    choices.extend([("shuffle_answers",),("time_limit_seconds",),"confirm"])
    answers=iter(choices)
    prompts=iter((["2"] if kind=="generated" else [])+["Math practice","120"])
    reports=[]
    seen=[]
    def choose(screen,title,items,**kw):
        seen.append((title,items,kw))
        return next(answers)
    monkeypatch.setattr(ui,"choose",choose)
    monkeypatch.setattr(ui,"edit_text",lambda *a:next(prompts))
    monkeypatch.setattr(ui,"show_report",lambda screen,title,lines,**kw:reports.append((title,lines)) or True)
    admin_menu.execute(None,path,"admin-practice-create")
    d,=definitions.list_definitions(path)
    result=definitions.inspect_definition(path,d["id"])
    assert result["qualifications"]==["alpha","beta"]
    assert result["population_kind"]==kind and result["question_count"]==2
    assert result["fixed_question_ids"]==(list(ids) if kind=="fixed" else [])
    assert result["shuffle_answers"] and not result["shuffle_questions"]
    assert result["time_limit_seconds"]==120 and result["allow_overrides"]==["time_limit_seconds"]
    assert seen[-1][2]["initial_key"]=="cancel"
    assert "SECRET KEY" not in str(reports)+str(seen)
    assert list_sessions(path)==[]


@pytest.mark.parametrize("step",["intro","program","qualifications","content","mode","count","name",
                                 "shuffle","time","override","review","confirm"])
def test_cancel_never_creates_definition(fixture,monkeypatch,step):
    path,_=fixture
    def choose(screen,title,items,**kw):
        keys=[i.key for i in items]
        if title=="Practice | Select program":
            return None if step=="program" else "math"
        if title=="Practice | Select qualifications":
            return None if step=="qualifications" else ("alpha",)
        if title=="Practice | Source content":
            return None if step=="content" else "genuine"
        if title.startswith("Practice | Population"):
            return None if step=="mode" else "generated"
        if title=="Practice | Default shuffling":
            return None if step=="shuffle" else ()
        if title=="Practice | Settings learners may override":
            return None if step=="override" else ()
        assert "confirm" in keys
        return "cancel" if step=="confirm" else pytest.fail("unexpected confirmation")
    def text(screen,title):
        if "Question count" in title:
            return None if step=="count" else "1"
        if "Examination name" in title:
            return None if step=="name" else "Practice"
        return None if step=="time" else ""
    def report(screen,title,lines,**kw):
        return not ((step=="intro" and title=="Create Practice Exam") or
                    (step=="review" and title=="Review Practice definition"))
    monkeypatch.setattr(ui,"choose",choose)
    monkeypatch.setattr(ui,"edit_text",text)
    monkeypatch.setattr(ui,"show_report",report)
    ui.create(None,path)
    assert definitions.list_definitions(path)==[]


@pytest.mark.parametrize("value",["0","-1","1.5","NaN","9999999999999999999999999","١","1; DROP TABLE question"])
def test_bad_number_rejected(value):
    with pytest.raises(ValueError):
        ui._number(value,10)


def test_optional_time_and_number_retry(monkeypatch):
    answers=iter(["invalid"," 12 "])
    messages=[]
    monkeypatch.setattr(ui,"edit_text",lambda *a:next(answers))
    monkeypatch.setattr(ui,"show_report",lambda *a,**kw:messages.append(a))
    assert ui._number_prompt(None,"Count",20)==(True,12)
    assert len(messages)==1
    assert ui._number(" ",20,optional=True) is None


def test_control_characters_in_imported_content_are_not_rendered(fixture):
    path,ids=fixture
    # Exercise display safety independent of current source import validation.
    assert ui._safe("Hello\x1b[2J\n\u202eWorld")=="Hello [2J  World"
    assert len(ui._safe("x"*10000))==240
    rows=ui._fixed_items(path,ids)
    assert len(rows)==2 and "SECRET KEY" not in str(rows)


def test_inspect_is_key_free_and_preserves_selection(fixture,monkeypatch):
    path,ids=fixture
    did=definitions.create_definition(path,"math",("alpha",),"Practice",fixed_ids=ids)
    answers=iter([str(did),None])
    initial=[]
    reports=[]
    def choose(screen,title,items,**kw):
        initial.append(kw["initial_key"])
        return next(answers)
    monkeypatch.setattr(ui,"choose",choose)
    monkeypatch.setattr(ui,"show_report",lambda screen,title,lines,**kw:reports.append(lines))
    ui.inspect(None,path)
    assert initial==[None,str(did)]
    assert "SECRET KEY" not in str(reports)
    assert ", ".join(str(i) for i in ids) in reports[0]


def test_empty_eligible_scope_cannot_create(fixture,monkeypatch):
    path,_=fixture
    answers=iter(["math",("alpha",),"synthetic"])
    reports=[]
    monkeypatch.setattr(ui,"choose",lambda *a,**kw:next(answers))
    monkeypatch.setattr(ui,"show_report",lambda screen,title,lines,**kw:reports.append(title) or True)
    ui.create(None,path)
    assert reports[-1]=="No eligible questions"
    assert definitions.list_definitions(path)==[]
