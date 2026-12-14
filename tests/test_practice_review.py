"""Post-completion Practice review and sitting lifecycle."""
from contextlib import closing
from dataclasses import replace
import pytest

from ham_lme import practice_menu as ui, practice_session as practice
from ham_lme import practice_definition as definitions, program_scope, session
from ham_lme.answer_formats import ChoiceResponse
from ham_lme.catalog import eligible_question_ids
from ham_lme.database import connect
from ham_lme.pool_ingest import Assignment, ChoiceQuestionRecord, SourceRevision, install_revision
from ham_lme.scoped_learning import create_scoped_session
from ham_lme.retention import history

DAY="2026-12-10"
Q=ChoiceQuestionRecord("q1","1","Original?",(("a","A"),("b","B"),("c","C")),
                       "multiple-selection",("a","c"),"p1",True)
Q2=replace(Q,source_question="q2",wording="Second?")
SOURCE=SourceRevision("review-fixture","1","fixture",(Q,Q2),effective_from="2020-01-01")


@pytest.fixture
def data(sample_db):
    program_scope.create_program(sample_db,"math","Math",(("basic","Basic"),))
    install_revision(sample_db,SOURCE,b"fixture",assignments=(Assignment("math","basic"),))
    with closing(connect(sample_db)) as db:
        ids=eligible_question_ids(db,"math",("basic",),as_of=DAY)
    did=definitions.create_definition(sample_db,"math",("basic",),"Practice",fixed_ids=ids)
    return sample_db,ids,did


def finish(path,did):
    sid=practice.start(path,did)
    practice.submit(path,sid,0,ChoiceResponse((2,)),1)
    practice.submit(path,sid,1,ChoiceResponse((1,3)),1)
    return sid


def evidence(path,ids):
    with closing(connect(path)) as db:
        return [history(db,qid) for qid in ids]


@pytest.mark.parametrize("position",[0,1])
def test_live_review_denied_even_for_answered_question(data,position):
    path,ids,did=data
    sid=practice.start(path,did)
    practice.submit(path,sid,0,ChoiceResponse((2,)),1)
    before=evidence(path,ids)
    with pytest.raises(ValueError,match="only after completion"):
        practice.review_question(path,sid,position)
    assert evidence(path,ids)==before


@pytest.mark.parametrize("position",[True,-1,10000,2])
def test_invalid_review_position(data,position):
    path,_,did=data
    sid=finish(path,did)
    with pytest.raises(ValueError,match="position"):
        practice.review_question(path,sid,position)


def test_review_frozen_choices_and_no_new_evidence(data):
    path,ids,did=data
    sid=finish(path,did)
    before=evidence(path,ids)
    install_revision(path,replace(SOURCE,revision="2",effective_from="2026-01-01",
        questions=(replace(Q,source_revision="2",wording="Revised?"),Q2)),b"revised")
    first=practice.review_question(path,sid,0)
    assert first.question.wording=="Original?" and first.question.choices==("A","B","C")
    assert first.selected==(2,) and first.correct_positions==(1,3) and first.outcome=="incorrect"
    assert practice.review_question(path,sid,1).outcome=="correct"
    assert evidence(path,ids)==before


def test_expiry_review_unanswered_no_fabricated_evidence(data,monkeypatch):
    path,ids,_=data
    did=definitions.create_definition(path,"math",("basic",),"Timed",fixed_ids=ids,time_limit_seconds=1)
    clock=[1000.]
    monkeypatch.setattr(practice,"_now",lambda:clock[0])
    sid=practice.start(path,did)
    clock[0]=1001.
    detail=practice.review_question(path,sid,0)
    assert detail.outcome=="unanswered" and detail.selected==() and detail.correct_positions==(1,3)
    assert practice.status(path,sid)["outcome"]=="expired"
    assert evidence(path,ids)==[(),()]


def test_review_uses_frozen_shuffled_display_order(data,monkeypatch):
    path,ids,_=data
    class RNG:
        def shuffle(self,items):
            items.append(items.pop(0))
    monkeypatch.setattr(practice,"SystemRandom",RNG)
    did=definitions.create_definition(path,"math",("basic",),"Shuffled",fixed_ids=ids,shuffle_answers=True)
    sid=practice.start(path,did)
    for pos in range(2):
        practice.submit(path,sid,pos,ChoiceResponse((2,3)),1)
    detail=practice.review_question(path,sid,0)
    assert detail.question.choices==("B","C","A")
    assert detail.correct_positions==detail.selected==(2,3) and detail.outcome=="correct"


def test_archive_restore_preserves_evidence_and_definition(data):
    path,ids,did=data
    sid=finish(path,did)
    before=evidence(path,ids)
    definition=definitions.read_definition(path,did)
    practice.archive(path,sid)
    assert practice.list_sittings(path)==[]
    assert practice.list_sittings(path,include_archived=True)[0]["archived_at"]
    assert practice.review_question(path,sid,0).outcome=="incorrect"
    practice.archive(path,sid,archived=False)
    assert practice.list_sittings(path)[0]["id"]==sid
    assert evidence(path,ids)==before and definitions.read_definition(path,did)==definition


def test_active_archive_denied(data):
    path,_,did=data
    sid=practice.start(path,did)
    with pytest.raises(ValueError,match="before archiving"):
        practice.archive(path,sid)
    assert practice.list_sittings(path)[0]["archived_at"] is None


def test_learning_session_cannot_be_managed_or_reviewed_as_practice(data):
    path,_,_=data
    sid=create_scoped_session(path,1,("basic",),program_code="math",as_of=DAY)
    for call in (lambda:practice.archive(path,sid),lambda:practice.review_question(path,sid,0),
                 lambda:practice.discard(path,sid)):
        with pytest.raises(ValueError,match="Unknown Practice"):
            call()
    assert session.list_sessions(path)[0]["id"]==sid


@pytest.mark.parametrize("scope,expected",[("missed",["0"]),("incorrect",["0"]),("all",["0","1"])])
def test_review_menu_filter_and_readonly_details(data,monkeypatch,scope,expected):
    path,ids,did=data
    sid=finish(path,did)
    before=evidence(path,ids)
    picks=iter([scope,"0",None,None])
    reports=[]
    def choose(screen,title,items,**kwargs):
        if title=="Practice | Select question":
            assert [i.key for i in items]==expected
        return next(picks)
    monkeypatch.setattr(ui,"choose",choose)
    monkeypatch.setattr(ui,"show_report",lambda screen,title,lines,**kw:reports.append(lines))
    ui.review(None,path,sid)
    assert "Your selection: 2" in reports[0] and "Correct selection: 1, 3" in reports[0]
    assert evidence(path,ids)==before


@pytest.mark.parametrize("decision",["review-cancel","confirm-cancel","discard"])
def test_manage_discard_confirmation_and_evidence_replay(data,monkeypatch,decision):
    path,ids,did=data
    sid=finish(path,did)
    before=evidence(path,ids)
    choices=iter([str(sid),"discard",*([] if decision=="review-cancel" else
                    ["discard" if decision=="discard" else "cancel"]),None])
    def choose(screen,title,items,**kwargs):
        if title=="Permanently discard sitting?":
            assert kwargs["initial_key"]=="cancel"
        return next(choices)
    monkeypatch.setattr(ui,"choose",choose)
    monkeypatch.setattr(ui,"show_report",lambda screen,title,lines,**kw:decision!="review-cancel")
    ui.manage(None,path)
    assert definitions.read_definition(path,did)["id"]==did
    if decision=="discard":
        assert practice.list_sittings(path,include_archived=True)==[]
        assert evidence(path,ids)==[(),()]
    else:
        assert practice.list_sittings(path)[0]["id"]==sid
        assert evidence(path,ids)==before


def test_practice_back_reopens_filter_and_dashboard(data, monkeypatch):
    path, ids, did = data
    sid = finish(path, did)
    before = evidence(path, ids)
    choices = iter(["incorrect", None, "all", None, None])
    filters = []
    dashboards = []

    def pick(screen, title, items, **kwargs):
        if title == "Practice | Review answers":
            filters.append(kwargs.get("initial_key"))
        return next(choices)

    def report(screen, title, lines, **kwargs):
        dashboards.append(title)
        return len(dashboards) == 1

    monkeypatch.setattr(ui, "choose", pick)
    monkeypatch.setattr(ui, "show_report", report)
    ui.show_results(None, path, sid)
    assert filters == [None, "incorrect", "all"]
    assert dashboards == ["Practice | Results"] * 2
    assert evidence(path, ids) == before
