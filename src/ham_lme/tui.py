"""Two-pane terminal examination interface."""
import curses
import textwrap
import time
from .export import export_session
from .session import next_question, submit, load_attempts, session_status, session_statistics

def question_lines(q):
    return [q.wording, ""] + [f"{letter}. {choice[1]}" for letter,choice in zip("ABCD",q.choices)] + (
        ["", f"Figure: {q.figure} (viewer not implemented)"] if q.figure else [])

def evaluation_lines(a):
    correct = next(letter for letter,choice in zip("ABCD",a.question.choices)
                   if choice[0] == a.question.correct_choice)
    return [f"{a.question.official_id} | Class {a.question.license_class}",
            *question_lines(a.question), "",
            f"Your answer: {a.displayed_choice} ({a.confidence})",
            f"Correct answer: {correct}",
            "CORRECT" if a.correct else "INCORRECT"]

def score_lines(stats):
    lines = []
    for label, s in [("Overall",stats["overall"]), *stats["classes"].items()]:
        lines.append(f"{label}: {s['correct']}/{s['total']} correct; {s['mastered']} certain correct")
    return lines

def wrap_lines(lines, width):
    return [part for line in lines for part in (textwrap.wrap(line,width=width) or [""])]

def run(path, sid):
    curses.wrapper(_run,path,sid)

def _run(screen,path,sid):
    screen.keypad(True)
    entry = ""
    error = ""
    offsets = [0,0]
    started = time.monotonic()
    current = next_question(path,sid)
    export_message = None
    while True:
        screen.erase()
        h,w = screen.getmaxyx()
        if h < 12 or w < 64:
            screen.addnstr(0,0,"Resize to at least 64 columns x 12 rows; Q quits.",max(0,w-1))
            screen.refresh()
            if screen.getch() in (ord("q"),ord("Q"),17):
                return
            continue
        mid = w//2
        status = session_status(path,sid)
        attempts = load_attempts(path,sid)
        stats = session_statistics(path,sid)
        left = ["PREVIOUS QUESTION", ""]
        left += evaluation_lines(attempts[-1]) if attempts else [f"Session {sid}", "No answers yet."]
        left += ["", "RUNNING SCORE", *score_lines(stats)]
        right = [f"QUESTION {status['answered']+1} OF {status['total']}", ""]
        if current:
            right += question_lines(current[1])
        else:
            if export_message is None:
                try:
                    export_message = str(export_session(path,sid))
                except (OSError, ValueError) as exc:
                    export_message = f"Export failed: {exc}; use export command to retry."
            right = ["EXAM COMPLETE", "", *score_lines(stats), "", "Diagnostic export:", export_message]
        for y in range(h-1):
            screen.addch(y,mid,curses.ACS_VLINE)
        for i,(lines,x,width) in enumerate(((left,0,mid-1),(right,mid+2,w-mid-3))):
            wrapped = wrap_lines(lines,width)
            offsets[i] = max(0,min(offsets[i],max(0,len(wrapped)-(h-4))))
            for y,line in enumerate(wrapped[offsets[i]:offsets[i]+h-4]):
                screen.addnstr(y,x,line,width)
        screen.addnstr(h-3,mid+2,error,w-mid-3)
        prompt = "Answer (e.g. CC): "+entry if current else "Q: exit"
        screen.addnstr(h-2,mid+2,prompt,w-mid-3)
        screen.addnstr(h-1,0,"Up/Down: right scroll | PgUp/PgDn: left scroll | Q: save & quit",w-1)
        screen.move(h-2,min(w-2,mid+2+len(prompt)))
        screen.refresh()
        key = screen.getch()
        if key in (ord("q"),ord("Q"),17):
            return
        if key == curses.KEY_UP:
            offsets[1]-=1
        elif key == curses.KEY_DOWN:
            offsets[1]+=1
        elif key == curses.KEY_PPAGE:
            offsets[0]-=max(1,h-5)
        elif key == curses.KEY_NPAGE:
            offsets[0]+=max(1,h-5)
        elif current and key in (10,13,curses.KEY_ENTER):
            try:
                submit(path,sid,current[0],entry,time.monotonic()-started)
            except ValueError as exc:
                error = str(exc)
            else:
                current = next_question(path,sid)
                entry,error = "",""
                offsets = [0,0]
                started = time.monotonic()
        elif key in (curses.KEY_BACKSPACE,127,8):
            entry = entry[:-1]
        elif current and 32 <= key <= 126 and len(entry)<12:
            entry += chr(key)
