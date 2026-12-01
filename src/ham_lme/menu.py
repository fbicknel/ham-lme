"""Amateur radio adapter for the generic examination selector."""
import curses
import sqlite3
from .selector import Item, choose
from .form import Field, edit_form
from .session import (list_sessions, create_session, review_session,
                      rename_session, archive_session, discard_session, presentation_options)
from .engine import select_questions
from .config import load_config
from .tui import run

POOLS = (Item("T", "Technician"), Item("G", "General"), Item("E", "Amateur Extra"))


def picker_items(rows, operation):
    return [Item(str(r["id"]), r["name"] or "(unnamed)",
                 f'#{r["id"]} | {r["created"]} | {r["answered"]} answered | ' +
                 (f'{r["mastered"]}/{r["population"]} mastered'
                  if r["mastered"] is not None else f'{r["population"]} questions'))
            for r in rows if not r["archived"] and
            bool(r["completed"]) == (operation == "review")]


def prompt(screen, title, default=""):
    value = default
    while True:
        h, w = screen.getmaxyx()
        screen.erase()
        if h >= 3 and w > 1:
            screen.addnstr(0, 0, title, w-1)
            screen.addnstr(1, 0, value[-max(1,w-2):] + "_", w-1)
            screen.addnstr(2, 0, "Enter accept | Esc cancel", w-1)
        screen.refresh()
        key = screen.get_wch()
        if key == "\x1b":
            return None
        if key in ("\n", "\r", curses.KEY_ENTER):
            return value
        if key in ("\b", "\x7f", curses.KEY_BACKSPACE):
            value = value[:-1]
        elif isinstance(key, str) and key.isprintable():
            value += key


def new_exam(screen, path):
    fields = [Field("name", "Name (optional)", ""),
              Field("mode", "Mode", "adaptive", ("adaptive", "conventional")),
              Field("count", "Number of questions", "10")]
    fields += [Field("pool_"+p.key, p.label, True) for p in POOLS]
    fields += [Field("instant", "Instant answers", True),
               Field("active_right", "Active question on right", False),
               Field("show_active_mastery", "Show active mastery", False)]

    def validate(values):
        count = values["count"]
        if not count.isdecimal() or int(count) < 1:
            return "Question count must be positive"
        if not any(values["pool_"+p.key] for p in POOLS):
            return "Select at least one question pool"
        return None

    result = edit_form(screen, "New examination", fields, validate)
    if result is None:
        return None
    action, values = result
    name, mode, count = (values[k] for k in ("name", "mode", "count"))
    pools = tuple(p.key for p in POOLS if values["pool_"+p.key])
    options = {k: values[k] for k in ("instant", "active_right", "show_active_mastery")}
    adaptive = mode == "adaptive"
    config = load_config() if adaptive else None
    questions = select_questions(path, int(count), pools,
                                 outstanding_percent=config.outstanding_percent if config else 0)
    kwargs = {"name": name.strip() or None, "presentation_options": options}
    if adaptive:
        kwargs.update(adaptive=True, mastery_policy=config.policy,
                      wider=select_questions(path, None, pools, shuffle_questions=False,
                                             shuffle_answers=False))
    sid = create_session(path, questions, **kwargs)
    return None if action == "save" else (sid, dict(new_examination=True, **options))


def select_action(screen, path):
    while True:
        action = choose(screen, "ham-lme | Examination Selector",
                        [Item("new", "New examination", "Create and start or save"),
                         Item("resume", "Resume examination", "Continue unfinished examination"),
                         Item("review", "Review examination", "Create from completed examination"),
                         Item("manage", "Manage examinations", "Rename, archive, restore or delete"), Item("quit", "Quit")])
        if action in (None, "quit"):
            return None
        try:
            if action == "manage":
                manage(screen, path)
                continue
            if action == "new":
                result = new_exam(screen, path)
                if result is not None:
                    return result
                continue
            items = picker_items(list_sessions(path), action)
            if not items:
                choose(screen, "No eligible examinations", [Item("back", "Back")])
                continue
            sid = choose(screen, action.title() + " examination", items)
            if sid is None:
                continue
            if action == "resume":
                return int(sid), presentation_options(path, int(sid))
            mode = choose(screen, "Review population",
                          [Item("all", "Entire original population"),
                           Item("outstanding", "Outstanding questions only")])
            if mode is None:
                continue
            name = prompt(screen, "Review examination name (optional)")
            if name is None:
                continue
            new_id = review_session(path, int(sid), outstanding=mode == "outstanding",
                                    name=name.strip() or None)
            return new_id, {"instant": True, "new_examination": True}
        except (ValueError, OSError, sqlite3.Error) as exc:
            choose(screen, "Error: " + str(exc), [Item("back", "Back")])


def launch(path):
    """Exit selector curses context before entering examination curses context."""
    while True:
        result = curses.wrapper(select_action, path)
        if result is None:
            return
        sid, options = result
        run(path, sid, **options)


def manage(screen, path):
    """Manage retained examinations, including archived records."""
    while True:
        rows = list_sessions(path, include_archived=True)
        if not rows:
            choose(screen, "No retained examinations", [Item("back", "Back")])
            return
        items = [Item(str(r["id"]), r["name"] or "(unnamed)",
                      f'#{r["id"]} | ' +
                      ("Archived | " if r["archived"] else "") +
                      ("Completed" if r["completed"] else "Unfinished") +
                      f' | {r["created"]}') for r in rows]
        key = choose(screen, "Manage examinations", items)
        if key is None:
            return
        row = next(r for r in rows if str(r["id"]) == key)
        sid = row["id"]
        label = f'#{sid} {row["name"] or "(unnamed)"}'
        action = choose(screen, label, [
            Item("rename", "Rename"),
            Item("restore", "Restore") if row["archived"] else Item("archive", "Archive"),
            Item("delete", "Delete permanently"), Item("back", "Back")])
        try:
            if action == "rename":
                name = prompt(screen, "Name (empty clears)", row["name"] or "")
                if name is not None:
                    rename_session(path, sid, name.strip() or None)
            elif action in ("archive", "restore"):
                archive_session(path, sid, action == "archive")
            elif action == "delete":
                confirmation = prompt(screen, f"Delete {label} permanently? Type DELETE {sid}")
                if confirmation == f"DELETE {sid}":
                    discard_session(path, sid)
        except (ValueError, OSError, sqlite3.Error) as exc:
            choose(screen, "Error: " + str(exc), [Item("back", "Back")])
