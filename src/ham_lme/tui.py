"""Two-pane terminal examination interface."""
import curses
from importlib.metadata import version
import re
import random
from .terminal_text import safe_text, wrap, write
import time
from .config import load_config
from .meter_display import (HistoryLine, LearningMeter, adjusted_line, draw_history_block,
                            draw_meter, meter_palette, meter_summary)
from .box_drawing import box_glyphs
from .appearance import menu_appearance, navigation_style
from .menu_layout import message_frame
from .terminal_policy import interactive_wrapper
from .figure_viewer import FigureManager
from .desktop_viewer import DesktopViewer
from .export import export_session
from .question_presentation import SessionChoice, TypedAttempt
from .answer_formats import SINGLE_CHOICE
from .typed_entry import parse_typed_entry, typed_character, typed_complete
from .session import next_question, submit, submit_choice, pending_mixer, decide_mixer, load_attempts, session_status, session_statistics, discard_session, session_checkpoint, rollback_session, mastery_report, question_feedback, question_history, visual_question_history, retention_feedback

def choice_labels(q):
    if isinstance(q,SessionChoice):
        return tuple(str(i) for i in range(1,len(q.choices)+1))
    return "ABCD"[:len(q.choices)]


def answer_character(entry, char, labels):
    """Accept only a valid next character; leave the entry intact on error."""
    if not entry:
        if char.upper() in labels:
            return char.upper(), ""
        return entry, "Invalid choice. Enter " + ", ".join(labels) + "."
    if len(entry) == 1 and char == "-":
        return entry + char, ""
    if (len(entry) == 1 or (len(entry) == 2 and entry.endswith("-"))) and char.upper() in "CREG":
        return entry + char.upper(), ""
    if instant_complete(entry):
        return entry, "Answer complete. Press Enter or edit."
    return entry, "Invalid confidence. Enter C, R, E or G."


def question_lines(q):
    lines = [q.wording, ""]
    if isinstance(q,SessionChoice):
        lines += ["Select one answer." if q.key.kind==SINGLE_CHOICE else "Select all correct answers.", ""]
    lines += [line for label,choice in zip(choice_labels(q),q.choices)
              for line in (f"{label}. {choice[1]}", "")]
    if q.figure:
        lines += ["", f"Figure: {q.figure} (F2: view active; F3: review)"]
    return lines


def _correct_positions(a):
    if isinstance(a,TypedAttempt):
        return tuple(i for i,c in enumerate(a.question.choices,1)
                     if c[0] in a.question.key.correct_ids)
    return tuple(i for i,c in enumerate(a.question.choices,1)
                 if c[0]==a.question.correct_choice)


def evaluation_lines(a):
    if isinstance(a,TypedAttempt):
        correct = _correct_positions(a)
        chosen = set(a.displayed_positions)
        lines = question_lines(a.question)
        # Text markers remain meaningful without color.
        for i in range(1,len(a.question.choices)+1):
            marker = (" [correct, selected]" if i in correct and i in chosen
                      else " [correct, missed]" if i in correct
                      else " [incorrect, selected]" if i in chosen else "")
            lines[4+2*(i-1)] += marker
        return [f"{a.question.official_id} | Qualification {a.question.license_class}",
                f"Your answer: {','.join(map(str,a.displayed_positions))} ({a.confidence})",
                f"Correct answer: {','.join(map(str,correct))}",
                "CORRECT" if a.correct else "INCORRECT",
                *lines]
    correct = next(letter for letter,choice in zip("ABCD",a.question.choices)
                   if choice[0] == a.question.correct_choice)
    return [f"{a.question.official_id} | Class {a.question.license_class}",
            *question_lines(a.question), "",
            f"Your answer: {a.displayed_choice} ({a.confidence})",
            f"Correct answer: {correct}",
            "CORRECT" if a.correct else "INCORRECT"]


def evaluation_styles(a, lines, width, good, bad):
    """Map only actual option rows to styles, including wrapped continuations."""
    typed = isinstance(a,TypedAttempt)
    correct = set(_correct_positions(a))
    chosen = set(a.displayed_positions) if typed else {ord(a.displayed_choice)-ord("A")+1}
    first = 10 if typed else 5  # two pane header rows, identity, question lines
    rows = {first+2*(i-1):i for i in range(1,len(a.question.choices)+1)}
    styles = {}
    index = 0
    for j,line in enumerate(lines):
        parts = wrap_lines([line],width)
        if j in rows:
            position = rows[j]
            style = good if position in correct else bad if position in chosen else 0
            for k in range(len(parts)):
                styles[index+k] = style
        index += len(parts)
    return styles


def score_lines(stats):
    lines = []
    for label, s in [("Overall",stats["overall"]), *stats["classes"].items()]:
        lines.append(f"{label}: {s['correct']}/{s['total']} correct; {s['mastered']} qualifying correct")
    return lines

def mastery_score_lines(report):
    lines = [f"Overall: {report['mastered']}/{report['population']} mastered"]
    for label, group in report.get("classes", {}).items():
        lines.append(f"{label}: {group['mastered']}/{group['population']} mastered")
    return lines

def mastery_lines(report):
    if report is None:
        return []
    lines = ["MASTERY", f"Mastered: {report['mastered']}/{report['population']} distinct questions",
             f"Reinforcing: {report['reinforcing']} | Deferred: {report['deferred']}",
             f"Unseen: {report['unseen']}",
             f"Qualifying answers: {report['qualifying']}/{report['presentations']}"]
    if report.get("mastered_at_entry") is not None:
        lines.append(f"Entry: {report['mastered_at_entry']} | New: {report['newly_mastered']} | Regressed: {report['regressed']}")
    external = report.get("external")
    if external and external["population"]:
        lines.append(f"External filler: {external['population']} | Reinforcing: {external['reinforcing']} | Deferred: {external['deferred']}")
    outcomes = {"mastered": "Mastery achieved",
                "cycle_exhausted": "Mastery cycle limit reached",
                "spacing_blocked": "Reinforcement blocked: insufficient eligible spacing"}
    if report["outcome"]:
        lines.append(outcomes[report["outcome"]])
        if "mastered_due" in report:
            lines.append(f"Mastered review due: {report['mastered_due']} | Not due: {report['mastered_not_due']}")
        if "revocations" in report:
            lines.append(f"Mastery revocations: {report['revocations']}")
        if report.get("outstanding"):
            lines += ["", "OUTSTANDING QUESTIONS"]
            for q in report["outstanding"]:
                lines.append(f"{q['official_id']} | {q['status']} | {q['presentations']} shown, {q['incorrect']} incorrect" + (" | external" if q["external"] else ""))
                lines.append(q["wording"])
    return lines


def mastery_segments(status, level, levels, width=None):
    """ASCII-safe segmented progress; numeric counts remain exact."""
    filled = levels if status == "mastered" else max(0,min(level,levels))
    if status in ("unseen","deferred"):
        filled = 0
    prefix = "Progress: "
    suffix = f" {filled}/{levels}"
    available = levels if width is None else min(levels,width-len(prefix)-len(suffix)-2)
    if available < 1:
        return prefix + suffix.strip()
    shown = filled * available // levels
    return prefix + "[" + "#"*shown + "-"*(available-shown) + "]" + suffix


def progress_category(line, status=None):
    """Classify exact progress counts, independently of bar width."""
    match = re.search(r"(\d+)/(\d+)$",line)
    if not match:
        return None
    earned,total = map(int,match.groups())
    if status == "unseen":
        return "unseen"
    if earned == total:
        return "full"
    if not earned:
        return "empty"
    if 2 * earned < total:
        return "early"
    if 4 * earned < 3 * total:
        return "middle"
    return "late"


def progress_palette(good, bad, *, colors=False):
    """Prefer extended colors without changing the terminal palette."""
    palette = dict(unseen=curses.A_BOLD, empty=bad, early=curses.A_BOLD,
                   middle=curses.A_BOLD, late=curses.A_BOLD, full=good)
    if not colors:
        return palette
    extended = getattr(curses, "COLORS", 0) >= 256
    for category, pair, preferred, fallback in (
        ("unseen", 4, 75, curses.COLOR_BLUE),
        ("early", 5, 208, curses.COLOR_YELLOW),
        ("middle", 3, curses.COLOR_YELLOW, curses.COLOR_YELLOW),
        ("late", 6, 154, curses.COLOR_GREEN),
    ):
        for color in (preferred, fallback) if extended else (fallback,):
            try:
                curses.init_pair(pair, color, -1)
                palette[category] = curses.A_BOLD | curses.color_pair(pair)
                break
            except curses.error:
                continue
    return palette


def feedback_lines(info, *, answered=False, width=None, graphical=True, progress=None, before=None):
    if info is None:
        return []
    def label(status, level):
        return f"Reinforcing {level}/{info['levels']}" if status == "reinforcing" else status.capitalize()
    current = label(info["status"], info["level"])
    prior = info["prior"]
    if answered and prior is not None:
        previous = label(*prior)
        if prior[0] == "mastered" and info["status"] != "mastered":
            current = "Mastery revoked; " + current
        elif info["status"] == "mastered":
            current = "Mastery retained" if prior[0] == "mastered" else "Mastery achieved"
        current = f"{previous} -> {current}"
    lines = [f"Mastery: {current}"]
    if info["status"] == "reinforcing":
        limit = info["max_cycles"]
        cycle = info["failed_cycles"] + 1
        lines[0] += f" | Cycle {cycle}/{limit}" if limit is not None else f" | Cycle {cycle} (unlimited)"
    if answered and info["interval"] is not None:
        lines.append(f"Next reinforcement: after {info['interval']} intervening {'question' if info['interval'] == 1 else 'questions'} (minimum)")
    lines.append(history_line(info, width=width, progress=progress, before=before if answered else None))
    if graphical:
        lines.append(mastery_segments(info["status"],info["level"],info["levels"],width))
    return lines


def history_line(info, *, width=None, progress=None, before=None):
    if progress is not None:
        return adjusted_line(info, progress, width, before)
    return "History: unanswered" if not info["presentations"] else "History: " + info.get("symbols", "")


def retention_lines(states, *, now=None):
    from datetime import datetime, timezone
    if states is None:
        return []
    before, after = states
    if after is None:
        return []
    interval = f"{after.interval_days:.1f} days"
    if before is not None:
        interval = (f"{before.interval_days:.1f} -> {interval}"
                    if before.interval_days != after.interval_days else interval + " (unchanged)")
    lines = ["Review interval: " + interval,
             "Next review: " + after.due_at.strftime("%Y-%m-%d %H:%M UTC")]
    now = now if now is not None else datetime.now(timezone.utc)
    if before is not None and before == after and now < after.due_at:
        remaining = (after.due_at - now).total_seconds() / 86400
        lines.append(f"Review not yet due: {remaining:.1f} days remaining")
    return lines


def wrap_lines(lines, width):
    result = []
    for line in lines:
        if isinstance(line, HistoryLine):
            result.append(line)
            continue
        for paragraph in safe_text(line,multiline=True).split("\n"):
            prefix = re.match(r"^(?:[A-D]|[1-9][0-9]*)\. ",paragraph)
            indent = " " * len(prefix[0]) if prefix and width > len(prefix[0])+1 else ""
            result.extend(wrap(paragraph,width,subsequent_indent=indent))
    return result

def prompt_row(height, visible_lines):
    return min(height-2, visible_lines+1)


CREG = "C Certain | R Reasoned | E Elimination | G Guess"

HELP_HEADINGS = ("HELP / ABOUT", "ANSWERING", "CONFIDENCE", "DISPLAY AND NAVIGATION", "SESSION COMMANDS")

def help_lines():
    def key(label, description):
        return f"{label:<14} {description}"
    return ["HELP / ABOUT", "", f"ham-lme {version('ham-lme')}",
            "MIT License", "https://github.com/fbicknel/ham-lme", "",
            "Learn-o-Meter: bottom to top, 10% per digit",
            "Red ! needs work, green + established,",
            "blue ~ introductory, dark unseen.", "",
            "History: recent answers, adjusted % and meter color.",
            "An arrow shows a change from the old rating to the new one.",
            "A miss counts once. Recovery earns one success.",
            "Intervening drills are excluded. A dash means no score yet.", "",
            "ANSWERING", key("A-D", "Select legacy answer"),
            key("1-C", "Numbered single choice plus confidence"),
            key("1,3-R", "Numbered multiple selection plus confidence"),
            key("Enter", "Submit (unless instant mode)"),
            key("Backspace", "Edit answer"), key("Esc", "Clear entry"), "",
            "CONFIDENCE", CREG, "",
            "History: | correct; . incorrect; __ earlier responses omitted.",
            "Counts include all retained answers; confidence does not affect correctness.",
            "Cycles count reinforcement attempts; a failed cycle restarts reinforcement.",
            "Progress: # earned segment; - remaining segment; numeric count is exact.", "",
            "DISPLAY AND NAVIGATION", key("Space", "Pause; Space or Esc resumes"),
            key("m", "Toggle active mastery (adaptive exams)"),
            key("Up/Down", "Scroll active question"),
            key("PgUp/PgDn", "Scroll evaluation or Help"),
            key("F2/F3", "Active/previous figure"),
            key("Ctrl-F", "Dismiss all figures"), "",
            "SESSION COMMANDS", key("Q", "Y save, D discard changes, Esc cancel"),
            key("Ctrl-Q", "Confirm save and quit application"),
            key(":w", "Save submitted progress"), key(":export", "Export JSON"),
            key(":wq / ZZ", "Save and leave examination"),
            key(":q / :quit / ZQ", "Confirm discard of unsaved progress"),
            key(":q! / :quit!", "Discard unsaved progress immediately"),
            "", "Esc: close Help"]

def pause_screen(screen):
    """Conceal examination content until Esc; return excluded duration."""
    began = time.monotonic()
    deadline = began
    position = None
    dimensions = None
    cursor = None
    try:
        try:
            cursor = curses.curs_set(0)
        except curses.error:
            pass
        screen.timeout(100)
        while True:
            now = time.monotonic()
            h, w = screen.getmaxyx()
            lines = ["ham-lme", "Space or Esc to resume"]
            width = max(0, w-1)
            if now >= deadline or dimensions != (h,w):
                choices = (max(0,h-2), max(0,width-max(map(len,lines))))
                previous = position
                position = (random.randint(0,choices[0]), random.randint(0,choices[1]))
                if position == previous:
                    if choices[1]:
                        position = (position[0], (position[1]+1) % (choices[1]+1))
                    elif choices[0]:
                        position = ((position[0]+1) % (choices[0]+1), position[1])
                dimensions = (h,w)
                deadline = now + 5
                screen.erase()
                y,x = position
                for i,line in enumerate(lines):
                    if y+i < h and width > x:
                        write(screen,y+i,x,line,width-x)
                screen.refresh()
            if screen.getch() in (27, ord(" ")):
                return time.monotonic() - began
    finally:
        screen.timeout(-1)
        if cursor is not None:
            try:
                curses.curs_set(cursor)
            except curses.error:
                pass


def instant_complete(entry):
    return re.fullmatch(r"[A-D]-?[CREG]", entry, re.I) is not None

def expiration_lines(path, sid, menu=False):
    status = session_status(path, sid)
    return ["TIME EXPIRED", f"Examination #{sid} retained",
            f"Answered: {status['answered']}/{status['total']} scheduled",
            *score_lines(session_statistics(path, sid)), "",
            "E: extend | U: continue untimed | R: restart timed exam",
            "Q / Esc: " + ("return to menu" if menu else "exit"),
            (f"Resume examination > #{sid}" if menu else f"ham-lme --db {path} resume {sid}")]


def expiration_choice(screen, path, sid, menu):
    # This screen runs in its own terminal context after the active exam exits.
    with navigation_style(screen, menu_appearance()) as attributes:
        return _expiration_choice(screen, path, sid, menu, attributes)


def _expiration_choice(screen, path, sid, menu, attributes):
    import math
    screen.keypad(True)
    entry = ""
    action = None
    error = ""
    offset = 0
    glyphs = box_glyphs(screen)
    while True:
        screen.erase()
        h, w = screen.getmaxyx()
        lines = expiration_lines(path, sid, menu)
        pinned = ((f"Minutes: {entry}", "selected"), (error, "title")) if action else ()
        frame, offset = message_frame(
            "Time expired", lines, offset, h, w, pinned=pinned, glyphs=glyphs,
            guidance=("Enter accept | Q/Esc back | Up/Down scroll" if action else
                      "E extend | U untimed | R restart | Q/Esc back | Up/Down scroll"))
        for line in frame.lines:
            write(screen,line.y, line.x, line.text, len(line.text), attributes[line.role])
        screen.refresh()
        key = screen.getch()
        if key in (curses.KEY_UP, curses.KEY_DOWN, curses.KEY_PPAGE, curses.KEY_NPAGE):
            offset += {curses.KEY_UP: -1, curses.KEY_DOWN: 1,
                       curses.KEY_PPAGE: -frame.page, curses.KEY_NPAGE: frame.page}[key]
            continue
        if key == 27 or key in (ord("q"), ord("Q")):
            return None, None
        if action:
            if key in (10, 13, curses.KEY_ENTER):
                try:
                    minutes = float(entry)
                    if not math.isfinite(minutes) or minutes <= 0:
                        raise ValueError
                    return action, minutes
                except ValueError:
                    error = "Enter a finite positive duration."
            elif key in (curses.KEY_BACKSPACE, 127, 8):
                entry = entry[:-1]
            elif 0 <= key < 128 and chr(key) in "0123456789.":
                entry += chr(key)
        elif key in (ord("u"), ord("U")):
            return "continue", None
        elif key in (ord("e"), ord("E"), ord("r"), ord("R")):
            action = "extend" if chr(key).lower() == "e" else "retake"


class ExitBoundary:
    """The database autosaves. This boundary controls intentional rollback only."""

    def __init__(self, path, sid, new):
        self.path, self.sid = path, sid
        self.saved = None if new else session_checkpoint(path, sid)

    def save(self):
        self.saved = session_checkpoint(self.path, self.sid)

    def changed(self):
        return self.saved is None or self.saved != session_checkpoint(self.path, self.sid)

    def discard(self):
        if self.saved is None:
            discard_session(self.path, self.sid)
        else:
            rollback_session(self.path, self.sid, self.saved)


def exit_dialog(screen, mode, new):
    """Return an exit intent or False to resume. Cancel is initially selected."""
    loss = "Delete this new sitting?" if new else "Undo changes since last save or resume?"
    title, choices = {
        "menu": ("Leave examination?", (("[Y] Save", "save"), ("[D] Discard", "discarded"), ("[Esc] Cancel", False))),
        "discard": (loss, (("[Y] Discard", "discarded"), ("[N] Cancel", False))),
        "application": ("Save and quit Test Foundry?", (("[Y] Quit", "application"), ("[N] Cancel", False))),
    }[mode]
    actions = "   ".join(label for label, _ in choices)
    hint = "Left/Right  Enter selects  Esc cancels"
    default = selected = len(choices) - 1
    while True:
        h, w = screen.getmaxyx()
        width = min(w - 1, max(len(title), len(actions), len(loss), len(hint)) + 4)
        lines = [title, loss if mode == "menu" else "", actions, hint]
        if width >= max(map(len, lines)) + 2 and h >= 6:
            glyphs = box_glyphs(screen)
            edge = glyphs.horizontal * (width - 2)
            lines = [glyphs.tl + edge + glyphs.tr,
                     *(glyphs.vertical + line.center(width - 2) + glyphs.vertical for line in lines),
                     glyphs.bl + edge + glyphs.br]
        else:
            lines = [{"menu": "Y save/D undo", "application": "Y save+quit",
                      "discard": "Y discard"}[mode], "Esc cancel"]
        compact = len(lines) == 2
        if compact:
            selected = default
        highlight = "Esc cancel" if compact else choices[selected][0]
        for i, line in enumerate(lines[:h]):
            y = max(0, (h - len(lines)) // 2) + i
            x = max(0, (w - len(line)) // 2)
            write(screen, y, x, line, max(0, w - 1), curses.A_NORMAL)
            if highlight in line:
                start = x + line.index(highlight)
                write(screen, y, start, highlight, max(0, w - start - 1), curses.A_REVERSE)
        screen.refresh()
        key = screen.getch()
        if key in (27, ord("n"), ord("N")):
            return False
        if key in (10, 13, curses.KEY_ENTER):
            return choices[selected][1]
        if not compact and key in (curses.KEY_LEFT, curses.KEY_RIGHT):
            step = 1 if key == curses.KEY_RIGHT else -1
            selected = (selected + step) % len(choices)
            continue
        if h < 1 or (len(lines) == 2 and w <= len(lines[0])):
            continue
        if key in (ord("y"), ord("Y")):
            return choices[0][1]
        if mode == "menu" and key in (ord("d"), ord("D")):
            return "discarded"


def run(path, sid, *, instant=False, active_right=False, show_active_mastery=None, new_examination=False, minutes=None, text_mastery=False, menu=False):
    from .session import retake_session
    if show_active_mastery is None:
        show_active_mastery = load_config().show_active_mastery
    while True:
        boundary = ExitBoundary(path, sid, new_examination)
        with DesktopViewer() as backend:
            backend.check_available()
            with FigureManager(backend) as figures:
                result = interactive_wrapper(_run,path,sid,instant,active_right,figures,show_active_mastery,load_config().idle_timeout_seconds,minutes,text_mastery,boundary)
        if result == "discarded":
            boundary.discard()
        if result == "application":
            if menu:
                from .menu_commands import QuitApplication
                raise QuitApplication
            return
        if result == "completed":
            from .results_menu import show
            from .menu_commands import QuitApplication
            try:
                interactive_wrapper(show,path,sid)
            except QuitApplication:
                if menu:
                    raise
            return result
        if result != "time_expired":
            return result
        action, minutes = interactive_wrapper(expiration_choice, path, sid, menu)
        if action is None:
            return result
        new_examination = action == "retake"
        if new_examination:
            sid = retake_session(path, sid)


def evaluation_border(screen, x, width, height, attr):
    """Frame the evaluation pane without occupying the status row."""
    import locale
    left, right = x-1, x+width
    bottom = height-2
    glyphs = "██████" if attr else "┌┐└┘─│"
    try:
        glyphs.encode(getattr(screen, "encoding", None) or locale.getpreferredencoding(False))
    except (UnicodeError, LookupError):
        glyphs = "++++-|"
    tl, tr, bl, br, horizontal, vertical = glyphs
    for y, a, b in ((0, tl, tr), (bottom, bl, br)):
        screen.addstr(y,left,a,attr)
        screen.addstr(y,right,b,attr)
        for col in range(x,right):
            screen.addstr(y,col,horizontal,attr)
    for y in range(1,bottom):
        screen.addstr(y,left,vertical,attr)
        screen.addstr(y,right,vertical,attr)


def reinforcement_choice(screen):
    """Exclusive modal; return False on Escape or default confirmation."""
    reinforce = False
    while True:
        h, w = screen.getmaxyx()
        width = min(52, w - 2)
        if width >= 4 and h >= 7:
            x, y = (w - width) // 2, (h - 7) // 2
            glyphs = box_glyphs(screen)
            write(screen,y, x, glyphs.tl + glyphs.horizontal * (width - 2) + glyphs.tr, width)
            for offset in range(1, 6):
                write(screen,y + offset, x, glyphs.vertical + " " * (width - 2) + glyphs.vertical, width)
            write(screen,y + 6, x, glyphs.bl + glyphs.horizontal * (width - 2) + glyphs.br, width)
            write(screen,y + 1, x + 2, "Incorrect supplementary question", width - 4, curses.A_BOLD)
            write(screen,y + 2, x + 2, "Reinforce it in this examination?", width - 4)
            if width >= 38:
                write(screen,y + 4, x + 2, "Yes - Reinforce", 15, curses.A_REVERSE if reinforce else 0)
                write(screen,y + 4, x + 20, "No - Defer", 10, 0 if reinforce else curses.A_REVERSE)
            else:
                write(screen,y + 4, x + 2, "Yes" if reinforce else "No (defer)", width - 4, curses.A_REVERSE)
            write(screen,y + 5, x + 2, "Y/N | Left/Right + Enter | Esc: defer", width - 4)
        screen.refresh()
        key = screen.getch()
        if key == curses.KEY_LEFT:
            reinforce = True
        elif key == curses.KEY_RIGHT:
            reinforce = False
        elif key in (ord("y"), ord("Y")):
            return True
        elif key in (ord("n"), ord("N"), 27):
            return False
        elif key in (10, 13, curses.KEY_ENTER):
            return reinforce
        elif key == curses.KEY_RESIZE:
            screen.erase()


def _run(screen,path,sid,instant=False,active_right=False,directory=None,show_active_mastery=False,idle_timeout_seconds=0,minutes=None,text_mastery=False,boundary=None):
    from .study_timer import StudyTimer
    timer = StudyTimer(minutes, time.monotonic())
    screen.keypad(True)
    command = None
    def ask(mode):
        nonlocal started, last_activity
        before = time.monotonic()
        result = exit_dialog(screen, mode, boundary is None or boundary.saved is None)
        last_activity = time.monotonic()
        elapsed = last_activity - before
        started += elapsed
        timer.exclude(elapsed)
        return result

    z_pending = False
    good = curses.A_BOLD | curses.A_REVERSE
    bad = curses.A_UNDERLINE
    palette = progress_palette(good, bad)
    if curses.has_colors():
        try:
            curses.start_color()
            curses.use_default_colors()
            curses.init_pair(1,curses.COLOR_GREEN,-1)
            curses.init_pair(2,curses.COLOR_RED,-1)
            good = curses.A_BOLD | curses.color_pair(1)
            bad = curses.A_BOLD | curses.color_pair(2)
            palette = progress_palette(good, bad, colors=True)
        except curses.error:
            pass
    entry = ""
    error = ""
    warning = ""
    warning_until = None
    offsets = [0,0]
    help_started = None
    instruction_lines = None
    help_offset = 0
    help_flash_until = None
    started = time.monotonic()
    last_activity = started
    timing_quality = "measured"
    before_answer = None
    meter = LearningMeter(path, sid) if path is not None else None
    meter_styles = meter_palette(menu_appearance().palette == "monochrome") if meter else None
    current = next_question(path,sid)
    pending = pending_mixer(path,sid) if current is None and path is not None else None
    export_message = None
    while True:
        if current is None and pending is None and path is not None and session_status(path,sid)["completed"]:
            try:
                export_session(path,sid)
            except (OSError,ValueError):
                pass  # Retained evidence is authoritative; export remains separately available.
            return "completed"
        typed = bool(current and isinstance(current[1],SessionChoice))
        if current and timer.expired(time.monotonic()):
            return "time_expired"
        screen.erase()
        h,w = screen.getmaxyx()
        if (h < 12 or w < 64) and pending is not None:
            reinforce = reinforcement_choice(screen)
            decide_mixer(path,sid,pending,reinforce)
            timer.exclude(time.monotonic()-started)
            current = next_question(path,sid)
            pending = None
            started = last_activity = time.monotonic()
            continue
        if h < 12 or w < 64:
            write(screen,0,0,"Resize to at least 64 columns x 12 rows; Q quits.",max(0,w-1))
            screen.refresh()
            if current and timer.deadline is not None:
                screen.timeout(250)
            try:
                resize_key = screen.getch()
            finally:
                screen.timeout(-1)
            if resize_key in (ord("q"),ord("Q"),17):
                intent = ask("application" if resize_key == 17 else "menu")
                if intent:
                    return None if intent == "save" else intent
            continue
        mid = w//2
        status = session_status(path,sid)
        attempts = load_attempts(path,sid)
        stats = session_statistics(path,sid)
        report = mastery_report(path,sid)
        ax,aw = (mid+3,w-mid-5) if active_right else (2,mid-4)
        rx,rw = (2,mid-4) if active_right else (mid+3,w-mid-5)
        counts = meter.read(status["answered"]) if meter is not None else None
        history = getattr(meter, "history", {})
        previous_progress = history.get(attempts[-1].question.id) if attempts and history else None
        active_progress = history.get(current[1].id) if current and history else None
        previous_feedback = active_feedback = None
        left = ["PREVIOUS QUESTION", ""]
        left += evaluation_lines(attempts[-1]) if attempts else [f"Session {sid}", "No answers yet."]
        if report is not None and attempts:
            previous_feedback = question_feedback(path,sid,status["answered"]-1,answered=True)
            left += feedback_lines(previous_feedback,progress=previous_progress, before=before_answer,answered=True,width=rw-2,graphical=not text_mastery)
            left += retention_lines(retention_feedback(path,sid,status["answered"]-1,load_config().retention))
        elif attempts:
            left.append(history_line(visual_question_history(path, attempts[-1].question.id), progress=previous_progress, before=before_answer, width=rw-2))
        left += ["", "RUNNING SCORE", *(mastery_score_lines(report) if report is not None else score_lines(stats))]
        if report is not None:
            left += ["", *mastery_lines(report)]
        if help_started is not None:
            left = instruction_lines if instruction_lines is not None else help_lines()
            if instruction_lines is None and counts and counts.total:
                left[2:2] = meter_summary(counts) + [""]
            if current and show_active_mastery:
                left[1:1] = [f"Class {current[1].license_class} | Question {status['answered']+1} | {current[1].official_id}"]
        right = [f"QUESTION {status['answered']+1}" if report is not None else f"QUESTION {status['answered']+1} OF {status['total']}", ""]
        if report is not None:
            right += [f"Initial population: {report['population']}", f"Mastered: {report['mastered']}/{report['population']}", f"Minimum questions remaining: {report.get('minimum_remaining', 0)}", ""]
        if status.get("name"):
            right[1:1] = [status["name"]]
        if current:
            if report is not None and show_active_mastery:
                right += [f"Class {current[1].license_class} | {current[1].official_id}"]
                active_feedback = question_feedback(path,sid,current[0])
                right += feedback_lines(active_feedback, progress=active_progress, width=aw,graphical=not text_mastery) + [""]
            elif show_active_mastery:
                right += [history_line(visual_question_history(path, current[1].id), progress=active_progress, width=aw), ""]
            right += question_lines(current[1])
            if typed:
                right += ["Enter e.g. 1-C" if current[1].key.kind==SINGLE_CHOICE else "Enter e.g. 1,3-C"]
        elif pending is not None:
            right = ["SUPPLEMENTARY QUESTION", "", "Choose whether to reinforce or defer."]
        else:
            if export_message is None:
                try:
                    export_message = str(export_session(path,sid))
                except (OSError, ValueError) as exc:
                    export_message = f"Export failed: {exc}; use export command to retry."
            right = ["EXAM COMPLETE", "", *score_lines(stats), "", *mastery_lines(report), "", "Diagnostic export:", export_message]
            if status.get("name"):
                right.insert(1,status["name"])
            if report is not None:
                right.insert(2, f"Total presentations: {report['presentations']}")
        ax,aw = (mid+3,w-mid-5) if active_right else (2,mid-4)
        rx,rw = (2,mid-4) if active_right else (mid+3,w-mid-5)
        legend = wrap_lines([CREG], aw) if current else []
        capacity = h-6-len(legend)
        border_attr = (good if attempts[-1].correct else bad) if attempts else curses.A_NORMAL
        evaluation_border(screen,rx,rw,h,curses.A_NORMAL if help_started is not None else border_attr)
        for i,(lines,x,width) in enumerate(((left,rx+1,rw-2),(right,ax,aw))):
            wrapped = wrap_lines(lines,width)
            styles = {}
            if i == 0 and attempts and help_started is None:
                styles = evaluation_styles(attempts[-1],lines,width,good,bad)
            is_help = i == 0 and help_started is not None
            offset = max(0,min(help_offset if is_help else offsets[i],max(0,len(wrapped)-capacity)))
            if is_help:
                help_offset = offset
            else:
                offsets[i] = offset
            for y,line in enumerate(wrapped[offset:offset+capacity]):
                attr = curses.A_BOLD if line in HELP_HEADINGS or line in ("HELP / ABOUT","PREVIOUS QUESTION","RUNNING SCORE","EXAM COMPLETE","CORRECT","INCORRECT") or line.startswith("QUESTION ") else curses.A_NORMAL
                if i == 0 and line in ("CORRECT","INCORRECT"):
                    attr |= good if line == "CORRECT" else bad
                if line.startswith("Progress: ") and not is_help:
                    feedback = previous_feedback if i == 0 else active_feedback
                    category = progress_category(line, feedback.get("status") if feedback else None)
                    attr |= palette.get(category, 0)
                write(screen,y+(2 if i == 0 else 0),x,line,width,attr | styles.get(y+offset,0))
                if isinstance(line, HistoryLine):
                    draw_history_block(screen, y+(2 if i == 0 else 0), x, line, meter_styles)
            if i == 1:
                visible = min(capacity,len(wrapped)-offsets[i])
                if len(wrapped)>capacity:
                    write(screen,capacity,x,f"Lines {offsets[i]+1}-{offsets[i]+visible}/{len(wrapped)}",width)
        py = h-3-len(legend) if error or warning or len(wrapped)>capacity else min(h-3-len(legend),visible+1)
        if error:
            write(screen,py-1,ax,error,aw)
        prompt = (("Answer: " if instant or typed else "Answer (e.g. CC): ")+entry) if current else "" if pending is not None else "Q: exit"
        if typed and len(prompt)>aw:
            prompt = "<"+prompt[-(aw-1):]
        if command is not None:
            prompt = ":"+command
        write(screen,py,ax,prompt,aw)
        if warning:
            write(screen,py+1,ax,warning,aw,bad)
        for i,line in enumerate(legend):
            write(screen,py+2+i,ax,line,aw,curses.A_DIM)
        if help_started is not None:
            hint = "Help: PgUp/PgDn scroll | Esc close"
            write(screen,h-1,0,hint,w-1)
            if help_flash_until is not None:
                prefix = "Help: PgUp/PgDn scroll | "
                write(screen,h-1,len(prefix),"Esc close",w-1-len(prefix),curses.A_REVERSE | curses.A_BOLD)
        else:
            write(screen,h-1,0,f"{timer.label(time.monotonic()) if current else ''}Session {sid} | h: Help | Space: pause | Up/Down: active | PgUp/PgDn: review | Ctrl-R/T: instruction | F2/F3: figures | Q: quit",w-1)
        if counts is not None and current:
            draw_meter(screen, counts, h, w, meter_styles)
        screen.move(py,min(ax+aw-1,ax+len(prompt)))
        screen.refresh()
        if pending is not None:
            reinforce = reinforcement_choice(screen)
            decide_mixer(path,sid,pending,reinforce)
            timer.exclude(time.monotonic()-started)
            current = next_question(path,sid)
            pending = None
            started = last_activity = time.monotonic()
            continue
        now = time.monotonic()
        idle_deadline = last_activity + idle_timeout_seconds if current and idle_timeout_seconds and help_started is None and command is None and not z_pending else None
        deadlines = [d for d in (help_flash_until, warning_until, idle_deadline) if d is not None]
        if current and timer.deadline is not None:
            deadlines.append(min(timer.deadline, now+1))
        if deadlines:
            screen.timeout(max(1, int((min(deadlines) - now) * 1000)))
            try:
                key = screen.getch()
            finally:
                screen.timeout(-1)
        else:
            key = screen.getch()
        now = time.monotonic()
        if current and timer.expired(now):
            return "time_expired"
        if idle_deadline is not None and now >= idle_deadline:
            timing_quality = "interrupted"
            paused = pause_screen(screen)
            started += paused
            timer.exclude(paused)
            last_activity = time.monotonic()
            continue
        if warning_until is not None and now >= warning_until:
            warning, warning_until = "", None
        if help_flash_until is not None and now >= help_flash_until:
            help_flash_until = None
        if key == -1:
            continue
        if key != curses.KEY_RESIZE:
            last_activity = now
        if help_started is not None:
            if key == 27:
                started += time.monotonic() - help_started
                help_started = None
                instruction_lines = None
                help_flash_until = None
            elif key in (curses.KEY_PPAGE, curses.KEY_NPAGE):
                help_offset += max(1,capacity) * (-1 if key == curses.KEY_PPAGE else 1)
            elif key not in (-1, curses.KEY_RESIZE):
                help_flash_until = time.monotonic() + 0.6
            elif key == -1:
                help_flash_until = None
            continue
        if command is not None:
            if key == 27:
                command = None
            elif key in (10,13,curses.KEY_ENTER):
                action,command = command,None
                if action == "export":
                    try:
                        error = "Exported: " + str(export_session(path,sid))
                    except (OSError, ValueError) as exc:
                        error = f"Export failed: {exc}"
                elif action in ("w", "w!", "wq", "w!q", "wq!"):
                    if boundary is None:
                        boundary = ExitBoundary(path, sid, True)
                    boundary.save()
                    if "q" in action:
                        return
                    error = "Progress saved"
                elif action in ("q", "quit", "q!", "quit!"):
                    if boundary is not None and not boundary.changed():
                        return
                    if action.endswith("!") or ask("discard"):
                        return "discarded"
                else:
                    error = "Unknown command"
            elif key in (8,127,curses.KEY_BACKSPACE):
                command = command[:-1]
            elif 32 <= key <= 126 and len(command)<16:
                command += chr(key)
            continue
        if z_pending:
            z_pending = False
            if key == ord("Z"):
                return
            if key == ord("Q") and ask("discard"):
                return "discarded"
            continue
        if key == ord(" ") and current:
            paused = pause_screen(screen)
            started += paused
            timer.exclude(paused)
            last_activity = time.monotonic()
            continue
        if key == ord("m"):
            if current and report is not None:
                show_active_mastery = not show_active_mastery
            continue
        if key in (18,20):
            from .instruction import access_instruction
            position = (current[0] if current else None) if key == 18 else (status["answered"]-1 if attempts else None)
            if position is None:
                error = "No question in this pane"
                continue
            try:
                lessons = access_instruction(path,sid,position,after=key == 20)
            except ValueError as exc:
                error = str(exc)
                continue
            if not lessons:
                error = "No instructional material available"
                continue
            instruction_lines = ["INSTRUCTION", ""]
            for lesson in lessons:
                instruction_lines.extend([lesson["title"], "", *lesson["body"].splitlines(), ""])
            if key == 18:
                instruction_lines[1:1] = ["Assisted answer: no mastery credit", ""]
            help_started = time.monotonic()
            help_offset = 0
            continue
        if key == ord("h"):
            help_started = time.monotonic()
            help_offset = 0
            continue
        if key == ord("Z"):
            z_pending = True
            continue
        if key == ord(":"):
            command = ""
            continue
        if key in (17, ord("q"), ord("Q")):
            intent = ask("application" if key == 17 else "menu")
            if intent:
                return None if intent == "save" else intent
            continue
        if key == 27:
            entry,error = "",""
            warning, warning_until = "", None
            continue
        if key == 6:
            if directory is not None:
                directory.close_all()
            error = "Figure windows dismissed"
            continue
        if key in (curses.KEY_F2,curses.KEY_F3):
            q = (current[1] if current else None) if key == curses.KEY_F2 else (attempts[-1].question if attempts else None)
            try:
                if q is None:
                    raise ValueError("No question in this pane")
                if directory is None:
                    raise ValueError("Figure viewer unavailable")
                directory.show(path,q)
                error = "Figure viewer launched"
            except (ValueError,OSError) as exc:
                error = str(exc)
            continue
        if key == curses.KEY_UP:
            offsets[1]-=1
        elif key == curses.KEY_DOWN:
            offsets[1]+=1
        elif key == curses.KEY_PPAGE:
            offsets[0]-=max(1,capacity)
        elif key == curses.KEY_NPAGE:
            offsets[0]+=max(1,capacity)
        elif key in (curses.KEY_BACKSPACE,127,8):
            entry = entry[:-1]
            error = ""
            warning, warning_until = "", None
        elif current and 32 <= key <= 126:
            if typed:
                entry, warning = typed_character(entry,chr(key),current[1])
            else:
                entry, warning = answer_character(entry, chr(key), choice_labels(current[1]))
            warning_until = time.monotonic() + 3 if warning else None
            error = ""
            if warning:
                continue
        complete = typed_complete(entry,current[1]) if typed else instant_complete(entry)
        if current and (key in (10,13,curses.KEY_ENTER) or (instant and complete)):
            try:
                if typed:
                    response,confidence = parse_typed_entry(entry,current[1])
                    submit_choice(path,sid,current[0],response,confidence,time.monotonic()-started,
                                  timing_quality=timing_quality)
                elif timing_quality == "measured":
                    submit(path,sid,current[0],entry,time.monotonic()-started)
                else:
                    submit(path,sid,current[0],entry,time.monotonic()-started,timing_quality=timing_quality)
            except ValueError as exc:
                error = str(exc)
            else:
                # Capture only a successfully submitted answer, before the meter refresh.
                before_answer = active_progress
                current = next_question(path,sid)
                pending = pending_mixer(path,sid) if current is None and path is not None else None
                entry,error = "",""
                warning, warning_until = "", None
                offsets = [0,0]
                started = time.monotonic()
                last_activity = started
                timing_quality = "measured"
