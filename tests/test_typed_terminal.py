"""Typed terminal entry, feedback and end-to-end mixed-format sessions."""
from contextlib import closing
from dataclasses import replace
import curses

import pytest

from ham_lme import tui, database, program_scope
from ham_lme.answer_formats import ChoiceKey, ChoiceResponse, SINGLE_CHOICE, MULTIPLE_SELECTION
from ham_lme.question_presentation import SessionChoice, TypedAttempt
from ham_lme.typed_entry import parse_typed_entry, typed_character, typed_complete
from ham_lme.pool_ingest import Assignment, ChoiceQuestionRecord, QuestionRecord, SourceRevision, install_revision
from ham_lme.scoped_learning import create_scoped_session
from ham_lme.session import load_attempts, next_question, session_status


def question(kind=MULTIPLE_SELECTION,count=12):
    return SessionChoice(1,"fixture","A","1","Question?",
        tuple((f"id-{i}",f"Choice {i}") for i in range(1,count+1)),
        ChoiceKey(kind,("id-1","id-12") if kind==MULTIPLE_SELECTION else ("id-1",)),None,True)


@pytest.mark.parametrize("value,positions,confidence",[
    ("1,12-C",(1,12),"C"),("12,1-r",(12,1),"R"),("2-E",(2,),"E"),("10,11-G",(10,11),"G")
])
def test_parse_typed_entry(value,positions,confidence):
    q=question()
    assert parse_typed_entry(value,q)==(ChoiceResponse(positions),confidence)
    assert typed_complete(value,q)


@pytest.mark.parametrize("value",["","1","1-","1C","0-C","13-C","1,1-C","1,,2-C",
    "01-C","1-X","1-CG","1 2-C","1,-C","1,2--C"])
def test_invalid_entry(value):
    assert not typed_complete(value,question())
    with pytest.raises(ValueError):
        parse_typed_entry(value,question())


def test_single_choice_no_commas():
    q=question(SINGLE_CHOICE)
    assert typed_character("1",",",q)[0]=="1"
    assert typed_complete("12-C",q)
    assert not typed_complete("1,2-C",q)


def test_multi_digit_prefix_and_duplicate_rejection():
    q=question()
    entry=""
    for char in "12,1-r":
        entry,warning=typed_character(entry,char,q)
        assert not warning
    assert entry=="12,1-R" and typed_complete(entry,q)
    for before,char in (("12,","0"),("12,1","2"),("12,1","3"),("","0"),("1-","x"),("1-C","R")):
        assert typed_character(before,char,q)[0]==before
        assert typed_character(before,char,q)[1]


def test_all_selected_cannot_append_comma():
    q=replace(question(SINGLE_CHOICE,2),key=ChoiceKey(MULTIPLE_SELECTION,("id-1","id-2")))
    assert typed_character("1,2",",",q)[0]=="1,2"
    assert typed_complete("1,2-C",q)


def test_numbered_question_and_evaluation_markers():
    q=question()
    lines=tui.question_lines(q)
    assert "Select all correct answers." in lines
    assert "12. Choice 12" in lines
    assert "fixture" not in "\n".join(lines)
    assert not any("correct, selected" in l for l in lines)
    a=TypedAttempt(q,(1,2),("id-1","id-2"),"R",False)
    evaluation=tui.evaluation_lines(a)
    assert "1. Choice 1 [correct, selected]" in evaluation
    assert "2. Choice 2 [incorrect, selected]" in evaluation
    assert "12. Choice 12 [correct, missed]" in evaluation
    assert "Your answer: 1,2 (R)" in evaluation
    assert "Correct answer: 1,12" in evaluation
    assert "INCORRECT" in evaluation
    assert evaluation[2]=="Correct answer: 1,12"


def test_color_styles_follow_wrapped_numbered_options():
    a=TypedAttempt(question(),(1,2),("id-1","id-2"),"C",False)
    lines=["PREVIOUS QUESTION","",*tui.evaluation_lines(a)]
    styles=tui.evaluation_styles(a,lines,15,101,202)
    first=len(tui.wrap_lines(lines[:10],15))
    second=len(tui.wrap_lines(lines[:12],15))
    last=len(tui.wrap_lines(lines[:32],15))
    assert styles[first]==101 and styles[first+1]==101
    assert styles[second]==202 and styles[last]==101


@pytest.fixture
def mixed(sample_db):
    program_scope.create_program(sample_db,"security","Security",(("A","Alpha"),))
    source=SourceRevision("typed-terminal","1","fixture",(
        ChoiceQuestionRecord("single","1","True?",(("yes","Yes"),("no","No")),
            SINGLE_CHOICE,("yes",),"p1"),
        ChoiceQuestionRecord("multi","1","Select all",tuple((str(i),f"Choice {i}") for i in range(1,13)),
            MULTIPLE_SELECTION,("1","12"),"p2"),
        QuestionRecord("legacy","1","Legacy?",tuple((c,c) for c in "ABCD"),"A","p3")),
        effective_from="2026-01-01")
    install_revision(sample_db,source,b"typed-terminal",assignments=(Assignment("security","A"),))
    program_scope.select_program(sample_db,"security")
    return sample_db


class Screen:
    def __init__(self,keys):
        self.keys=iter(keys)
        self.frames=[]
    def keypad(self,*args): pass
    def erase(self): self.frames.append([])
    def getmaxyx(self): return 40,120
    def addstr(self,*args): pass
    def addnstr(self,y,x,line,*args): self.frames[-1].append(line)
    def move(self,*args): pass
    def refresh(self): pass
    def timeout(self,*args): pass
    def getch(self): return next(self.keys)


@pytest.mark.parametrize("instant",[True,False])
def test_real_mixed_terminal_session(mixed,monkeypatch,tmp_path,instant):
    sid=create_scoped_session(mixed,None,("A",),as_of="2026-12-10",
                             shuffle_questions=False,shuffle_answers=False)
    # Help must not alter a partial typed response; backspace and Escape
    # work through the same entry buffer as the legacy interface.
    keys=[ord("1"),ord("h"),ord("2"),27,ord("-"),ord("C")]
    if not instant: keys.append(10)
    keys+=list(map(ord,"1,12-G"))
    if not instant: keys.append(10)
    keys+=list(map(ord,"AC"))
    if not instant: keys.append(10)
    keys.append(ord("q"))
    screen=Screen(keys)
    monkeypatch.setattr(curses,"has_colors",lambda:False)
    monkeypatch.setattr(tui,"export_session",lambda *args:tmp_path/"export.json")
    assert tui._run(screen,mixed,sid,instant=instant) == "completed"
    attempts=load_attempts(mixed,sid)
    assert [a.correct for a in attempts]==[True,True,True]
    assert [a.confidence for a in attempts]==["C","G","C"]
    assert attempts[0].displayed_positions==(1,)
    assert attempts[1].displayed_positions==(1,12)
    assert attempts[2].displayed_choice=="A"
    assert session_status(mixed,sid)["completed"]
    all_lines=[line for frame in screen.frames for line in frame]
    assert any("12. Choice 12" in line for line in all_lines)
    assert any("Correct answer: 1,12" in line for line in all_lines)


def test_typed_partial_edit_and_resume(mixed,monkeypatch,tmp_path):
    sid=create_scoped_session(mixed,None,("A",),as_of="2026-12-10",
                             shuffle_questions=False,shuffle_answers=False)
    monkeypatch.setattr(curses,"has_colors",lambda:False)
    monkeypatch.setattr(tui,"export_session",lambda *args:tmp_path/"export.json")
    first=Screen([ord("2"),27,ord("1"),ord("-"),ord("R"),ord("q"),ord("y")])
    tui._run(first,mixed,sid,instant=True)
    assert len(load_attempts(mixed,sid))==1 and next_question(mixed,sid)[1].official_id=="multi"
    second=Screen([*map(ord,"1,11"),127,ord("2"),ord("-"),ord("C"),
                   ord("A"),ord("C"),ord("q")])
    tui._run(second,mixed,sid,instant=True)
    assert [a.correct for a in load_attempts(mixed,sid)]==[True,True,True]


def test_multidigit_hanging_indent():
    assert tui.wrap_lines(["12. alpha beta gamma"],13)==["12. alpha","    beta","    gamma"]
