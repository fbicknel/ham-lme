"""Reusable single-screen terminal form controls."""
from dataclasses import dataclass
import curses
from .menu_commands import read_menu_key


@dataclass
class Field:
    key: str
    label: str
    value: object
    choices: tuple = ()


def edit_form(screen, title, fields, validate):
    """Edit fields in place; return (action, values), or None on cancellation."""
    fields = list(fields)
    actions = ("start", "save", "cancel")
    focus = offset = action = 0
    error = ""
    screen.keypad(True)
    def redraw():
        nonlocal offset
        h, w = screen.getmaxyx()
        screen.erase()
        def line(y, text, attr=0):
            if 0 <= y < h and w > 1:
                screen.addnstr(y, 0, text, w-1, attr)
        line(0, title, curses.A_BOLD)
        rows = []
        for f in fields:
            if isinstance(f.value, bool):
                value = "[x]" if f.value else "[ ]"
            else:
                value = str(f.value)
            rows.append(f"{f.label}: {value}")
        rows.append("  ".join("[" + a.title() + "]" if n == action else a.title()
                              for n, a in enumerate(actions)))
        page = max(1, h-4)
        offset = min(offset, max(0, len(rows)-page))
        offset = max(0, min(offset, focus))
        if focus >= offset+page:
            offset = focus-page+1
        if h >= 5:
            for n in range(offset, min(len(rows), offset+page)):
                line(n-offset+1, ("> " if n == focus else "  ")+rows[n],
                     curses.A_REVERSE if n == focus else 0)
        line(h-3, error)
        line(h-2, "Tab/Shift-Tab or Up/Down: field | Space: toggle")
        line(h-1, "Left/Right: choice | Enter: next/activate | Esc: cancel | Ctrl-Q: quit")
        return rows

    while True:
        rows = redraw()
        screen.refresh()
        text_field = focus < len(fields) and not isinstance(fields[focus].value, bool) and not fields[focus].choices
        key = read_menu_key(screen, allow_command=not text_field, redraw=redraw)
        if key is None:
            continue
        if key == "\x1b":
            return None
        if key == curses.KEY_RESIZE:
            continue
        if key in ("\t", curses.KEY_DOWN):
            focus = (focus+1) % len(rows)
        elif key in (curses.KEY_BTAB, curses.KEY_UP):
            focus = (focus-1) % len(rows)
        elif key in ("\n", "\r", curses.KEY_ENTER):
            if focus < len(fields):
                focus += 1
            elif actions[action] == "cancel":
                return None
            else:
                values = {f.key: f.value for f in fields}
                error = validate(values) or ""
                if not error:
                    return actions[action], values
        elif focus == len(fields):
            if key in (curses.KEY_LEFT, "h"):
                action = (action-1) % len(actions)
            elif key in (curses.KEY_RIGHT, "l", " "):
                action = (action+1) % len(actions)
        else:
            f = fields[focus]
            if isinstance(f.value, bool):
                if key == " ":
                    f.value = not f.value
            elif f.choices:
                if key in (curses.KEY_LEFT, curses.KEY_RIGHT, " "):
                    delta = -1 if key == curses.KEY_LEFT else 1
                    f.value = f.choices[(f.choices.index(f.value)+delta) % len(f.choices)]
            elif key in ("\b", "\x7f", curses.KEY_BACKSPACE):
                f.value = f.value[:-1]
            elif key == "\x15":
                f.value = ""
            elif isinstance(key, str) and key.isprintable():
                f.value += key
