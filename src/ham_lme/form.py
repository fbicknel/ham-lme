"""Reusable single-screen terminal form controls."""
from dataclasses import dataclass
import curses
from .menu_commands import read_menu_key
from .appearance import menu_appearance, navigation_style
from .box_drawing import box_glyphs
from .menu_layout import input_frame


@dataclass
class Field:
    key: str
    label: str
    value: object
    choices: tuple = ()


def edit_form(screen, title, fields, validate):
    """Edit fields in place; return (action, values), or None on cancellation."""
    preferences = menu_appearance()
    with navigation_style(screen, preferences) as attributes:
        return _edit_form(screen, title, fields, validate, attributes,
                          relaxed=preferences.spacing == "relaxed")


def _edit_form(screen, title, fields, validate, attributes, *, relaxed):
    fields = list(fields)
    actions = ("start", "save", "cancel")
    focus = offset = action = 0
    error = ""
    screen.keypad(True)
    glyphs = box_glyphs(screen)

    def is_text_field():
        return (focus < len(fields) and not isinstance(fields[focus].value, bool)
                and not fields[focus].choices)

    def redraw():
        nonlocal offset
        h, w = screen.getmaxyx()
        screen.erase()
        rows = []
        for n, f in enumerate(fields):
            value = ("[x]" if f.value else "[ ]") if isinstance(f.value, bool) else str(f.value)
            rows.append((("> " if n == focus else "  ") + f.label + ": ", value))
        rows.append((("> " if focus == len(fields) else "  "),
                     "  ".join("[" + a.title() + "]" if n == action else a.title()
                               for n, a in enumerate(actions))))
        frame, offset = input_frame(
            title, rows, focus, offset, h, w, error=error, relaxed=relaxed,
            tail_index=focus if is_text_field() else None,
            short_action="[" + actions[action].title() + "]",
            guidance=("Tab/Shift-Tab or Up/Down: field | Space: toggle",
                      "Left/Right: choice | Enter: next/activate | Esc: cancel | Ctrl-Q: quit"),
            glyphs=glyphs)
        for entry in frame.lines:
            screen.addnstr(entry.y, entry.x, entry.text, len(entry.text), attributes[entry.role])
        return rows

    while True:
        rows = redraw()
        screen.refresh()
        key = read_menu_key(screen, allow_command=not is_text_field(), redraw=redraw,
                            attributes=attributes)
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



def edit_text(screen, title, default=""):
    """Accept or cancel a literal single-line text value."""
    preferences = menu_appearance()
    with navigation_style(screen, preferences) as attributes:
        return _edit_text(screen, title, default, attributes,
                          relaxed=preferences.spacing == "relaxed")


def _edit_text(screen, title, value, attributes, *, relaxed):
    glyphs = box_glyphs(screen)

    def redraw():
        h, w = screen.getmaxyx()
        screen.erase()
        frame, _ = input_frame(
            title, [("", value + "_")], 0, 0, h, w,
            guidance=("Enter accept | Esc cancel | Ctrl-Q quit",),
            relaxed=relaxed, tail_index=0, glyphs=glyphs)
        for entry in frame.lines:
            screen.addnstr(entry.y, entry.x, entry.text, len(entry.text), attributes[entry.role])

    while True:
        redraw()
        screen.refresh()
        key = read_menu_key(screen, allow_command=False, redraw=redraw,
                            attributes=attributes)
        if key == "\x1b":
            return None
        if key in ("\n", "\r", curses.KEY_ENTER):
            return value
        if key in ("\b", "\x7f", curses.KEY_BACKSPACE):
            value = value[:-1]
        elif isinstance(key, str) and key.isprintable():
            value += key
