"""Global quit handling for menu input, separate from examination actions."""
import curses
from .box_drawing import box_glyphs
from .terminal_text import pad, write


class QuitApplication(Exception):
    """Unwind nested menu workflows without treating quit as Back."""


ENTER = ("\n", "\r", curses.KEY_ENTER)
BACKSPACE = ("\b", "\x7f", curses.KEY_BACKSPACE)


def _line(screen, y, text, attr=0):
    h, w = screen.getmaxyx()
    if 0 <= y < h and w > 1:
        write(screen,y,0,pad(text,w-1),w-1,attr)


def draw_quit_dialog(screen, yes, attributes=None):
    """Paint only the modal rectangle; leave the surrounding screen intact."""
    attrs = attributes or {"normal": curses.A_NORMAL, "title": curses.A_BOLD,
                           "selected": curses.A_REVERSE}
    h, w = screen.getmaxyx()
    width = min(52, w - 1)
    if width < 1 or h < 1:
        return

    def put(y, x, text, role="normal"):
        screen.addnstr(y, x, text, len(text), attrs[role])

    x = (w - 1 - width) // 2
    if h < 5 or width < 12:
        # A minimal terminal cannot fit a framed dialog.
        text = "Quit? [Y]/N" if yes else "Quit? Y/[N]"
        if width < len(text):
            text = "Y" if yes else "N"
        put(h // 2, x, text.center(width), "selected")
        return
    height = min(7, h)
    y = (h - height) // 2
    inside = width - 2
    glyphs = box_glyphs(screen)
    put(y, x, glyphs.tl + glyphs.horizontal * inside + glyphs.tr, "title")
    for row in range(1, height - 1):
        put(y + row, x, glyphs.vertical + " " * inside + glyphs.vertical)
    put(y + height - 1, x, glyphs.bl + glyphs.horizontal * inside + glyphs.br, "title")

    def centered(row, text, role="normal"):
        text = text[:inside]
        put(y + row, x + 1 + (inside - len(text)) // 2, text, role)

    centered(1, "Quit ham-lme?", "title")
    if height >= 7:
        centered(2, "Unsaved menu edits will be discarded.")
    choices = (" Yes ", " No ")
    total = sum(map(len, choices)) + 2
    if inside >= total:
        col = x + 1 + (inside - total) // 2
        put(y + height - 3, col, choices[0], "selected" if yes else "normal")
        put(y + height - 3, col + len(choices[0]) + 2, choices[1],
            "normal" if yes else "selected")
    else:
        centered(height - 3, "Yes" if yes else "No", "selected")
    centered(height - 2, "Y/N | Arrows | Enter | Esc")


def confirm_quit(screen, *, redraw=None, attributes=None):
    """Overlay a default-No modal on the current menu or form."""
    yes = False
    while True:
        if redraw is not None:
            # Repaint the backdrop into the buffer, without refreshing it
            # separately. This also handles terminal resize while modal.
            redraw()
        draw_quit_dialog(screen, yes, attributes)
        screen.refresh()
        key = screen.get_wch()
        if key in ("y", "Y"):
            return True
        if key in ("n", "N", "\x1b", "\x11"):
            return False
        if key in ENTER:
            return yes
        if key in ("h", curses.KEY_LEFT):
            yes = True
        elif key in ("l", curses.KEY_RIGHT):
            yes = False


def read_command(screen, *, redraw=None):
    command = ""
    while True:
        h, _ = screen.getmaxyx()
        _line(screen, h - 1, ":" + command + "_")
        screen.refresh()
        key = screen.get_wch()
        if key == curses.KEY_RESIZE and redraw is not None:
            redraw()
            continue
        if key == "\x1b":
            return None
        if key == "\x11":
            return "q"
        if key in ENTER:
            return command.strip()
        if key in BACKSPACE:
            command = command[:-1]
        elif isinstance(key, str) and key.isprintable() and len(command) < 32:
            command += key


def read_menu_key(screen, *, allow_command=True, redraw=None, attributes=None):
    """Read a key or consume a global command; raise only on confirmed quit.

    A colon remains ordinary text while a search or text field is edited.
    Ctrl-Q is available in both text and navigation contexts.
    """
    key = screen.get_wch()
    if key == "\x11":
        if confirm_quit(screen, redraw=redraw, attributes=attributes):
            raise QuitApplication()
        return None
    if key == ":" and allow_command:
        command = read_command(screen, redraw=redraw)
        if command == "q!" or (command == "q" and confirm_quit(screen, redraw=redraw, attributes=attributes)):
            raise QuitApplication()
        return None
    return key
