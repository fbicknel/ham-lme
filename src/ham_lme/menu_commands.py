"""Global quit handling for menu input, separate from examination actions."""
import curses


class QuitApplication(Exception):
    """Unwind nested menu workflows without treating quit as Back."""


ENTER = ("\n", "\r", curses.KEY_ENTER)
BACKSPACE = ("\b", "\x7f", curses.KEY_BACKSPACE)


def _line(screen, y, text, attr=0):
    h, w = screen.getmaxyx()
    if 0 <= y < h and w > 1:
        screen.addnstr(y, 0, text.ljust(w - 1), w - 1, attr)


def confirm_quit(screen):
    """Default No; no mutations or session-discard semantics."""
    yes = False
    while True:
        h, _ = screen.getmaxyx()
        screen.erase()
        _line(screen, max(0, h // 2 - 1), "Quit ham-lme? (Unsaved menu edits will be discarded.)", curses.A_BOLD)
        if h >= 2:
            _line(screen, h // 2, "  Yes      [No]" if not yes else " [Yes]      No")
        if h >= 3:
            _line(screen, min(h - 1, h // 2 + 1), "Y/N | Left/Right | Enter | Esc cancels")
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


def read_command(screen):
    command = ""
    while True:
        h, _ = screen.getmaxyx()
        _line(screen, h - 1, ":" + command + "_")
        screen.refresh()
        key = screen.get_wch()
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


def read_menu_key(screen, *, allow_command=True):
    """Read a key or consume a global command; raise only on confirmed quit.

    A colon remains ordinary text while a search or text field is edited.
    Ctrl-Q is available in both text and navigation contexts.
    """
    key = screen.get_wch()
    if key == "\x11":
        if confirm_quit(screen):
            raise QuitApplication()
        return None
    if key == ":" and allow_command:
        command = read_command(screen)
        if command == "q!" or (command == "q" and confirm_quit(screen)):
            raise QuitApplication()
        return None
    return key
