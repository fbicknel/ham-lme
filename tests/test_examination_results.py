"""Read-only shared results, original answer order and immediate completion."""
from contextlib import closing
from dataclasses import replace
from unittest.mock import MagicMock

import pytest

from ham_lme import examination_results as results, results_menu as ui, menu, tui, session
from ham_lme.database import connect
from ham_lme.engine import select_questions
from ham_lme.instruction import save_revision
from ham_lme.practice_definition import create_definition
from ham_lme.practice_session import start, submit as practice_submit, status
from ham_lme.answer_formats import ChoiceResponse
from ham_lme.mastery import Policy

DAY="2026-12-10"


def question(path):
    return select_questions(path,1,"T",synthetic=True,as_of=DAY,seed=3,shuffle_answers=False)[0]


def input_for(q,correct=True,confidence="C"):
    return next(label for label,c in zip("ABCD",q.choices)
                if (c[0]==q.correct_choice)==correct)+confidence


def completed(path):
    q=question(path)
    sid=session.create_session(path,[q],name="Finished")
    session.submit(path,sid,0,input_for(q),1)
    return sid,q


def test_repeated_presentations_preserve_permutation_and_confidence(sample_db):
    path=sample_db
    q=question(path)
    permuted=replace(q,choices=tuple(reversed(q.choices)))
    sid=session.create_session(path,[q,permuted])
    session.submit(path,sid,0,input_for(q,False),1)
    session.submit(path,sid,1,input_for(permuted,True,"G"),1)
    before=path.read_bytes()
    r=results.read(path,sid)
    assert len(r.questions)==1 and len(r.presentations)==2
    item=r.questions[0]
    assert item.outcome=="mixed" and item.mastery is None
    assert item.presentations[1].question.choices==permuted.choices
    assert item.presentations[1].confidence=="G"
    assert "Score: 1/2 (50.0%)" in results.summary_lines(r)
    assert "Conventional exams do not record a mastery snapshot." in results.summary_lines(r)
    assert path.read_bytes()==before


def test_completed_adaptive_mastery_not_current_projection(sample_db):
    path=sample_db
    q=question(path)
    sid=session.create_session(path,[q],adaptive=True,mastery_policy=Policy())
    pos,shown=session.next_question(path,sid)
    session.submit(path,sid,pos,input_for(shown),1)
    assert session.session_status(path,sid)["completed"]
    r=results.read(path,sid)
    assert r.questions[0].mastery=="mastered" and r.final_mastery["mastered"]==1
    later=session.create_session(path,[q])
    session.submit(path,later,0,input_for(q,False),1)
    assert results.read(path,sid)==r


@pytest.mark.parametrize("category",["Learning","Practice"])
def test_incomplete_results_denied_without_writes(sample_db,category):
    path=sample_db
    q=question(path)
    if category=="Learning":
        sid=session.create_session(path,[q])
    else:
        did=create_definition(path,"amateur-radio",("T",),"Practice",fixed_ids=(q.id,),synthetic=True)
        sid=start(path,did)
    before=path.read_bytes()
    with pytest.raises(ValueError,match="completed or expired"):
        results.read(path,sid)
    assert path.read_bytes()==before


def test_practice_expired_snapshot_has_no_confidence(sample_db,monkeypatch):
    path=sample_db
    q=question(path)
    from ham_lme import practice_session
    clock=[1000.]
    monkeypatch.setattr(practice_session,"_now",lambda:clock[0])
    did=create_definition(path,"amateur-radio",("T",),"Practice",fixed_ids=(q.id,),synthetic=True,time_limit_seconds=1)
    sid=start(path,did)
    clock[0]=1001.
    status(path,sid)
    before=path.read_bytes()
    r=results.read(path,sid)
    assert r.category=="Practice" and r.presentations[0].confidence is None
    assert r.questions[0].outcome=="unanswered"
    assert "Score: 0/1 (0.0%)" in results.summary_lines(r)
    assert not any("Confidence:" in line for line in results.summary_lines(r))
    assert path.read_bytes()==before


def test_review_and_instruction_are_read_only(sample_db):
    path=sample_db
    sid,q=completed(path)
    save_revision(path,"Explanation","This is a lesson",(q.id,),provenance="Local",license="MIT")
    before=path.read_bytes()
    choices=iter(["all","0","article:0","back",None,None])
    reports=[]
    ui.inspect(None,path,sid,pick=lambda *a,**kw:next(choices),
               report=lambda screen,title,lines,**kw:reports.append((title,lines)))
    assert any(title=="Instruction (read-only)" and "This is a lesson" in lines for title,lines in reports)
    assert any("[selected, correct]" in line for _,lines in reports for line in lines)
    assert path.read_bytes()==before
    with closing(connect(path)) as db:
        assert db.execute("SELECT count(*) FROM instructional_access").fetchone()[0]==0


def test_inspection_picker_includes_archived_completed_only(sample_db,monkeypatch):
    path=sample_db
    sid,q=completed(path)
    session.archive_session(path,sid)
    unfinished=session.create_session(path,[q])
    calls=[]
    picks=iter([str(sid),None])
    def pick(screen,title,items,*a,**kw):
        assert [i.key for i in items]==[str(sid)]
        assert "Archived" in items[0].detail
        return next(picks)
    monkeypatch.setattr(menu,"choose_at",pick)
    monkeypatch.setattr(ui,"show",lambda screen,path,sid:calls.append(sid))
    before=path.read_bytes()
    menu.execute_action(None,path,"inspect-results")
    assert calls==[sid] and path.read_bytes()==before


def test_completion_dispatches_shared_dashboard(sample_db,monkeypatch):
    path=sample_db
    sid,q=completed(path)
    calls=[]
    monkeypatch.setattr(tui,"DesktopViewer",MagicMock())
    monkeypatch.setattr(tui,"FigureManager",MagicMock())
    monkeypatch.setattr(tui,"interactive_wrapper",lambda fn,*a: "completed" if fn is tui._run else calls.append((fn,a)))
    assert tui.run(path,sid)=="completed"
    assert calls==[(ui.show,(path,sid))]


def test_completed_screen_leaves_active_exam_before_rendering(sample_db,monkeypatch):
    path=sample_db
    sid,q=completed(path)
    class Screen:
        def keypad(self,*a): pass
        def erase(self): pytest.fail("Active examination rendered after completion")
    monkeypatch.setattr(tui.curses,"has_colors",lambda:False)
    monkeypatch.setattr(tui,"export_session",lambda *a:None)
    assert tui._run(Screen(),path,sid)=="completed"


@pytest.mark.parametrize("sid",[True,0,-1,2**63,999999])
def test_invalid_results_identifier(sample_db,sid):
    with pytest.raises(ValueError):
        results.read(sample_db,sid)


def test_conventional_dashboard_and_inspection_exclude_adaptive_controls(sample_db):
    sid, _ = completed(sample_db)
    before = sample_db.read_bytes()
    report = results.read(sample_db, sid)
    assert not report.adaptive
    lines = results.summary_lines(report)
    assert "1–1: +" in lines
    assert not any(line.startswith(("Mastery:", "M mastered", "Unanswered questions")) for line in lines)
    choices = iter(["all", "0", None, None])
    details = []

    def pick(screen, title, items, **kwargs):
        assert all(item.key != "mastered" for item in items)
        return next(choices)

    ui.inspect(None, sample_db, sid, pick=pick,
               report=lambda screen, title, rows: details.extend(rows))
    assert "Confidence: C" in details
    assert not any("mastery event" in line for line in details)
    assert sample_db.read_bytes() == before


@pytest.mark.parametrize("missing_report", [False, True])
def test_adaptive_markers_survive_missing_aggregate(sample_db, missing_report):
    q = question(sample_db)
    sid = session.create_session(sample_db, [q], adaptive=True, mastery_policy=Policy())
    position, shown = session.next_question(sample_db, sid)
    assert session.submit(sample_db, sid, position, input_for(shown), 1).correct
    if missing_report:
        with closing(connect(sample_db)) as db, db:
            db.execute("UPDATE adaptive_exam SET final_report=NULL WHERE session_id=?", (sid,))
    report = results.read(sample_db, sid)
    assert report.adaptive
    lines = results.summary_lines(report)
    assert "Mastery: M" in lines
    assert any(line.startswith("M mastered") for line in lines)
    assert any("snapshot unavailable" in line for line in lines) == missing_report
    filters = []
    ui.inspect(None, sample_db, sid, pick=lambda screen, title, items, **kw: filters.extend(items))
    assert any(item.key == "mastered" for item in filters)


def test_empty_filter_returns_to_same_filter_then_dashboard(sample_db):
    sid, _ = completed(sample_db)
    before = sample_db.read_bytes()
    choices = iter(["incorrect", "all", None, None])
    history = []
    reports = []

    def pick(screen, title, items, **kwargs):
        history.append((title, kwargs.get("initial_key")))
        return next(choices)

    def report(screen, title, rows, **kwargs):
        reports.append(title)
        return len(reports) == 1

    ui.show(None, sample_db, sid, report=report, pick=pick)
    assert reports == ["Learning | Results", "Learning | Inspect", "Learning | Results"]
    assert history == [("Learning | Inspect answers", None),
                       ("Learning | Inspect answers", "incorrect"),
                       ("Learning | Select question", None),
                       ("Learning | Inspect answers", "all")]
    assert sample_db.read_bytes() == before


def test_back_from_repeated_answer_restores_presentation(sample_db):
    q = question(sample_db)
    sid = session.create_session(sample_db, [q, q])
    for pos in (0, 1):
        session.submit(sample_db, sid, pos, input_for(q), 1)
    choices = iter(["all", "0", "1", None, None, None])
    seen = []

    def pick(screen, title, items, **kwargs):
        seen.append((title, kwargs.get("initial_key")))
        return next(choices)

    ui.inspect(None, sample_db, sid, pick=pick, report=lambda *args: False)
    assert seen[-3:] == [("Select presentation", "1"),
                         ("Learning | Select question", "0"),
                         ("Learning | Inspect answers", "all")]


def test_escape_from_answer_skips_related_material(sample_db):
    sid, q = completed(sample_db)
    save_revision(sample_db, "Lesson", "Body", (q.id,), provenance="Local", license="MIT")
    choices = iter(["all", "0", None, None])

    def pick(screen, title, items, **kwargs):
        assert "Associated material" not in title
        return next(choices)

    ui.inspect(None, sample_db, sid, pick=pick, report=lambda *args: False)
    assert list(choices) == []
