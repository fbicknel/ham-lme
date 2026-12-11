"""Separate Practice learner navigation and timed, confidence-free terminal delivery."""
from contextlib import ExitStack
import curses
import math
import time

from . import practice_definition as definitions, practice_session as practice
from .answer_formats import ChoiceResponse, SINGLE_CHOICE
from .appearance import menu_appearance, navigation_style
from .box_drawing import box_glyphs
from .desktop_viewer import DesktopViewer
from .figure_viewer import FigureManager
from .menu_commands import ENTER, BACKSPACE, QuitApplication
from .menu_layout import message_frame
from .selector import Item, choose, show_report
from .practice_admin_menu import _number_prompt, _safe


def _pick(screen,title,rows):
    if not rows:
        show_report(screen,title,["No eligible Practice Exams."])
        return None
    selected=choose(screen,title,[Item(str(r["id"]),_safe(r["label"]),
        f'#{r["id"]} | '+_safe(r["program_code"])+
        (f' | {r["answered"]}/{r["total"]} answered' if "answered" in r
         else f' | {r["population_kind"]} | {r["question_count"]} questions'))
        for r in rows])
    return int(selected) if selected is not None else None


def _options(screen,d):
    allowed=set(d["allow_overrides"])
    result={}
    for key,label in (("shuffle_questions","Shuffle questions"),("shuffle_answers","Shuffle answers")):
        if key in allowed:
            option=choose(screen,"Practice | "+label,
                [Item("yes","Yes"),Item("no","No")],
                initial_key="yes" if d[key] else "no",searchable=False)
            if option is None:
                return None
            result[key]=option=="yes"
    if "time_limit_seconds" in allowed:
        choice=choose(screen,"Practice | Time limit",[
            Item("default","Use administrator default"),
            Item("untimed","Untimed"),Item("custom","Set time limit in seconds")],searchable=False)
        if choice is None:
            return None
        if choice=="untimed":
            result["time_limit_seconds"]=None
        elif choice=="custom":
            ok,seconds=_number_prompt(screen,"Practice | Time limit in seconds",definitions.MAX_SECONDS)
            if not ok:
                return None
            result["time_limit_seconds"]=seconds
    return result


def execute(screen,path,action,*,context):
    if action=="practice-take":
        if context is None:
            raise ValueError("Select an active program first")
        did=_pick(screen,"Practice | Select examination",definitions.list_definitions(path,
                  program_code=context.program_code))
        if did is None:
            return None
        d=definitions.inspect_definition(path,did)
        options=_options(screen,d)
        if options is None:
            return None
        effective={k:options.get(k,d[k]) for k in definitions.OVERRIDABLE}
        seconds=effective["time_limit_seconds"]
        lines=[_safe(d["label"]),f'{d["question_count"]} questions | {d["population_kind"]}',
               "Qualifications: "+", ".join(_safe(q,160) for q in d["qualifications"]),
               "Synthetic content" if d["synthetic"] else "Genuine content",
               f"Time limit: {seconds} seconds" if seconds is not None else "Untimed",
               f'Shuffle questions: {"Yes" if effective["shuffle_questions"] else "No"}',
               f'Shuffle answers: {"Yes" if effective["shuffle_answers"] else "No"}',
               "", "No confidence rating. Results appear only after completion or expiration.",
               "Answers are saved immediately. Leaving the sitting does not pause its time limit."]
        if d.get("profile"):
            lines.extend(["","Source-constrained profile (administrator recorded, not provider verified)",
                          "Reference: "+_safe(d["profile"]["reference"],512)])
            lines.extend(f"Source #{source}: {count} questions" for source,count in d["profile"]["source_quotas"])
        if not show_report(screen,"Practice | Review launch settings",lines,enter="Continue"):
            return None
        if choose(screen,"Start Practice Exam now?",[Item("cancel","Cancel"),Item("start","Start")],
                  initial_key="cancel",searchable=False)!="start":
            return None
        return practice.start(path,did,overrides=options),{"practice":True}
    if action in ("practice-resume","practice-results"):
        completed=action=="practice-results"
        rows=[r for r in practice.list_sittings(path) if bool(r["completed_at"])==completed]
        sid=_pick(screen,"Practice | Results" if completed else "Practice | Resume sitting",rows)
        if sid is None:
            return None
        if completed:
            show_results(screen,path,sid)
            return None
        return sid,{"practice":True,"resumed":True}
    if action=="practice-review":
        sid=_pick(screen,"Practice | Review completed sitting",
                  [r for r in practice.list_sittings(path) if r["completed_at"]])
        if sid is not None:
            review(screen,path,sid)
        return None
    if action=="practice-manage":
        manage(screen,path)
        return None
    raise ValueError("Unknown Practice learner action")


def parse_response(value,count,kind):
    """Strict bounded ASCII positions, no confidence token or implicit guessing."""
    digits=len(str(count))
    if len(value)>count*(digits+1)+count:
        raise ValueError("Response is too long")
    parts=[p.strip(" ") for p in value.split(",")]
    if (not parts or any(not p or len(p)>digits or not p.isascii() or not p.isdecimal()
                         for p in parts)):
        raise ValueError("Enter displayed numbers separated by commas")
    positions=tuple(int(p) for p in parts)
    if kind==SINGLE_CHOICE and len(positions)!=1:
        raise ValueError("Select exactly one answer")
    response=ChoiceResponse(positions)
    if max(positions)>count:
        raise ValueError("Display position out of range")
    return response


def _text(value):
    """Preserve visible text and line breaks; neutralize control/bidi characters."""
    return "".join(c if c.isprintable() or c=="\n" else " " for c in value)


def show_results(screen,path,sid):
    r=practice.results(path,sid)
    lines=[f"Practice Exam #{sid} — {r['outcome'].title()}",
           f"Score: {r['correct']}/{r['total']} ({100*r['correct']/r['total']:.1f}%)",
           f"Correct: {r['correct']}  Incorrect: {r['incorrect']}  Unanswered: {r['unanswered']}",
           "", "QUESTION RESULTS (+ correct / - incorrect / . unanswered)"]
    marks={"correct":"+","incorrect":"-","unanswered":"."}
    for i in range(0,r["total"],20):
        lines.append(f"{i+1}–{min(i+20,r['total'])}: "+
                     " ".join(marks[v] for v in r["questions"][i:i+20]))
    lines.extend(["","Unanswered questions count toward the score denominator but create no learner evidence.",
                  "Use Review Practice answers in the Practice menu for question details."])
    show_report(screen,"Practice | Results",lines)


def _countdown(s):
    if s["deadline"] is None:
        return "Untimed"
    remaining=max(0,math.ceil(s["deadline"]-practice._now()))
    return f"Time {remaining//60:02d}:{remaining%60:02d}"


def run(screen,path,sid,resumed=False):
    """Use a dedicated terminal loop, never the Learning TUI.

    Countdown continues during input, scrolling, quit confirmation and figures.
    Escape retains the sitting. No correctness, mastery or instruction before
    completion. All writes use the category-checked Practice submission API.
    """
    screen.keypad(True)
    with navigation_style(screen,menu_appearance()) as attrs, ExitStack() as resources:
        figures=None
        screen.timeout(250)
        try:
            while True:
                pending=practice.learner_question(path,sid)
                if pending is None:
                    break
                pos,q=pending
                progress=practice.status(path,sid)
                if progress["completed"]:
                    break
                started=time.monotonic()
                value=error=""
                offset=0
                quit_prompt=False
                command=None
                length_limit=len(q.choices)*(len(str(len(q.choices)))+2)
                lines=[_text(q.wording),"",
                       *[f"{n}. "+_text(text) for n,text in enumerate(q.choices,1)]]
                if q.figure:
                    lines.extend(["","Figure: "+_text(q.figure)+" (F2: view)"])
                while True:
                    deadline=progress["deadline"]
                    if deadline is not None:
                        now=practice._now()
                        if now<progress["started_at"] or now>=deadline:
                            practice.status(path,sid)
                            break
                    h,w=screen.getmaxyx()
                    prompt=("Select one number" if q.kind==SINGLE_CHOICE else "Select all applicable numbers, comma-separated")
                    entry=(": "+command if command is not None else
                           "Quit ham-lme? Y/N (default N)" if quit_prompt else "Answer: "+value[-max(1,min(w-12,58)):]+"_")
                    frame,offset=message_frame(f"Practice #{sid} | Question {pos+1}/{progress['total']}",
                        [prompt,"",*lines],offset,h,w,guidance="Enter submit | Arrows/PgUp/PgDn scroll | Esc save/back | Ctrl-Q quit",
                        pinned=((_countdown(progress),"title"),(entry,"selected"),(error,"normal")),
                        glyphs=box_glyphs(screen))
                    screen.erase()
                    for line in frame.lines:
                        screen.addnstr(line.y,line.x,line.text,len(line.text),attrs[line.role])
                    screen.refresh()
                    try:
                        key=screen.get_wch()
                    except curses.error:
                        continue
                    if quit_prompt:
                        if key in ("y","Y"):
                            raise QuitApplication()
                        if key in ("n","N","\x1b","\x11",*ENTER):
                            quit_prompt=False
                        continue
                    if command is not None:
                        if key=="\x1b":
                            command=None
                        elif key in ENTER:
                            if command=="q!":
                                raise QuitApplication()
                            quit_prompt=command=="q"
                            command=None
                        elif key in BACKSPACE:
                            command=command[:-1]
                        elif isinstance(key,str) and key.isprintable() and len(command)<32:
                            command+=key
                        continue
                    if key=="\x11":
                        quit_prompt=True
                    elif key==":":
                        command=""
                    elif key in ("\x1b","q","Q"):
                        return
                    elif key in (curses.KEY_UP,"k"):
                        offset-=1
                    elif key in (curses.KEY_DOWN,"j"):
                        offset+=1
                    elif key==curses.KEY_PPAGE:
                        offset-=frame.page
                    elif key==curses.KEY_NPAGE:
                        offset+=frame.page
                    elif key==curses.KEY_F2 and q.figure:
                        try:
                            if figures is None:
                                backend=resources.enter_context(DesktopViewer())
                                backend.check_available()
                                figures=resources.enter_context(FigureManager(backend))
                            figures.show(path,q)
                        except (ValueError,OSError) as exc:
                            error="Figure unavailable; consult the administrator."
                    elif key in BACKSPACE:
                        value=value[:-1]
                        error=""
                    elif key=="\x15":
                        value=error=""
                    elif key in ENTER:
                        try:
                            response=parse_response(value,len(q.choices),q.kind)
                        except ValueError as exc:
                            error=str(exc)
                            continue
                        try:
                            practice.submit(path,sid,pos,response,time.monotonic()-started,
                                            timing_quality="interrupted" if resumed else "measured")
                        except ValueError:
                            if practice.status(path,sid)["completed"]:
                                break
                            # Don't permit repeated attempts to probe correctness
                            # when a persistence or overlap constraint blocks a write.
                            screen.timeout(-1)
                            show_report(screen,"Practice answer not saved",[
                                "The response could not be recorded. Finish or discard overlapping unfinished Learning, or consult the administrator.",
                                "The sitting is retained; its deadline continues."])
                            return
                        resumed=False
                        break
                    elif isinstance(key,str) and key in "0123456789, " and len(value)<length_limit:
                        value+=key
                        error=""
                if figures is not None:
                    figures.close_all()
        finally:
            screen.timeout(-1)
    show_results(screen,path,sid)


def review(screen,path,sid):
    results=practice.results(path,sid)
    scope=choose(screen,"Practice | Review answers",[
        Item("missed","Incorrect and unanswered"),
        Item("incorrect","Incorrect only"),
        Item("all","All questions")],searchable=False)
    if scope is None:
        return
    items=[Item(str(i),f"Question {i+1}",outcome.title())
           for i,outcome in enumerate(results["questions"])
           if scope=="all" or outcome=="incorrect" or (scope=="missed" and outcome=="unanswered")]
    if not items:
        show_report(screen,"Practice | Review",["No questions in this category."])
        return
    initial=None
    while True:
        selected=choose(screen,"Practice | Select question",items,initial_key=initial)
        if selected is None:
            return
        initial=selected
        detail=practice.review_question(path,sid,int(selected))
        q=detail.question
        lines=[f"Question {int(selected)+1} | {detail.outcome.title()}",
               _text(q.wording),"",
               "Your selection: "+(", ".join(map(str,detail.selected)) or "Unanswered"),
               "Correct selection: "+", ".join(map(str,detail.correct_positions)),""]
        for n,text in enumerate(q.choices,1):
            marks=[]
            if n in detail.selected:
                marks.append("selected")
            if n in detail.correct_positions:
                marks.append("correct")
            lines.append(f"{n}. "+_text(text)+(" ["+", ".join(marks)+"]" if marks else ""))
        if q.figure:
            lines.extend(["","Figure: "+_text(q.figure)])
        show_report(screen,"Practice | Answer review",lines)
        if q.figure and choose(screen,"Practice | Figure",[
            Item("back","Back"),Item("view","View question figure")],searchable=False)=="view":
            try:
                with DesktopViewer() as backend, FigureManager(backend) as figures:
                    backend.check_available()
                    figures.show(path,q)
                    show_report(screen,"Practice | Figure",["Figure displayed. Enter closes viewer."])
            except (ValueError,OSError):
                show_report(screen,"Practice | Figure",["Figure unavailable; consult the administrator."])


def manage(screen,path):
    """Manage retained Practice sittings separately from immutable definitions."""
    while True:
        rows=practice.list_sittings(path,include_archived=True)
        if not rows:
            show_report(screen,"Practice | Manage sittings",["No retained sittings."])
            return
        sid=choose(screen,"Practice | Manage sittings",[
            Item(str(r["id"]),_safe(r["label"]),
                 f'#{r["id"]} | '+("Archived" if r["archived_at"] else "Completed" if r["completed_at"] else "Unfinished")+
                 f' | {r["answered"]}/{r["total"]} answered') for r in rows])
        if sid is None:
            return
        row=next(r for r in rows if r["id"]==int(sid))
        sid=int(sid)
        actions=[Item("back","Back")]
        if row["completed_at"]:
            actions.extend([Item("results","View results"),Item("review","Review answers"),
                            Item("restore","Restore sitting") if row["archived_at"] else Item("archive","Archive sitting")])
        actions.append(Item("discard","Discard sitting and its evidence"))
        action=choose(screen,f"Practice | Manage #{sid}",actions,initial_key="back",searchable=False)
        if action in ("back",None):
            continue
        if action=="results":
            show_results(screen,path,sid)
        elif action=="review":
            review(screen,path,sid)
        elif action in ("archive","restore"):
            practice.archive(path,sid,archived=action=="archive")
        elif action=="discard":
            if not show_report(screen,"Discard Practice sitting?",[
                f"Discard sitting #{sid}: "+_safe(row["label"]),
                f'{row["answered"]} saved answers will be removed.',
                "Mastery and retention will be reconstructed from surviving evidence.",
                "The examination definition is retained. This cannot be undone."],enter="Continue"):
                continue
            if choose(screen,"Permanently discard sitting?",[
                Item("cancel","Cancel"),Item("discard","Discard permanently")],
                initial_key="cancel",searchable=False)=="discard":
                practice.discard(path,sid)
                show_report(screen,"Practice | Sitting discarded",[f"Sitting #{sid} and its evidence removed."])
