import curses
import os
import signal
import select
import termios
import tty

import pytest

from ham_lme import menu, terminal_policy
from ham_lme.appearance import Appearance
from ham_lme.form import Field, edit_form
from ham_lme.menu_commands import QuitApplication, read_menu_key
from ham_lme.selector import Item, choose


class Screen:
    def __init__(self, keys, size=(24, 80)):
        self.keys = iter(keys)
        self.size = size
        self.lines = []
        self.history = []

    def getmaxyx(self):
        return self.size

    def get_wch(self):
        return next(self.keys)

    def keypad(self, value):
        pass

    def erase(self):
        self.lines = []

    def addnstr(self, y, x, text, length, attr=0):
        assert 0 <= y < self.size[0]
        assert x + len(text[:length]) <= self.size[1] - 1
        self.lines.append(text[:length])

    def refresh(self):
        self.history.extend(self.lines)


@pytest.mark.parametrize("keys", [
    ["\x11", "y"],
    [":", "q", "\n", "y"],
    [":", "q", "!", "\n"],
    ["\x11", curses.KEY_LEFT, "\n"],
    [":", "\x11", "y"],
])
def test_global_quit_commands(keys):
    screen = Screen(keys)
    with pytest.raises(QuitApplication):
        read_menu_key(screen)
    if "!" in keys:
        assert not any("Quit ham-lme?" in line for line in screen.history)


@pytest.mark.parametrize("keys", [
    ["\x11", "\n"],
    ["\x11", "n"],
    ["\x11", "\x1b"],
    [":", "q", "\n", "\n"],
    [":", "q", "\x1b"],
    [":", "x", "\n"],
])
def test_decline_or_cancel_quit(keys):
    screen = Screen(keys + ["j"])
    assert read_menu_key(screen) is None
    assert read_menu_key(screen) == "j"


def test_declined_quit_preserves_selection():
    screen = Screen(["j", "\x11", "\n", "\n"])
    assert choose(screen, "Menu", [Item("a", "Alpha"), Item("b", "Beta")],
                  navigation=True, appearance=Appearance()) == "b"


def test_global_quit_in_search_and_literal_colon():
    items = [Item("a", "Alpha"), Item("b", "Beta: detail")]
    screen = Screen(["/", ":", "\x11", "n", "\n", "\n"])
    assert choose(screen, "Records", items) == "b"
    with pytest.raises(QuitApplication):
        choose(Screen(["/", "b", "\x11", "y"]), "Records", items)


def test_form_text_and_prompt_colons():
    fields = [Field("name", "Name", "")]
    assert edit_form(Screen([":", "q", "\t", "\n"]), "Form", fields,
                     lambda v: None) == ("start", {"name": ":q"})
    assert menu.prompt(Screen([":", "q", "!", "\n"]), "Name") == ":q!"


@pytest.mark.parametrize("target", ["form", "prompt", "choice"])
def test_quit_from_nested_input(target):
    screen = Screen(["\x11", "y"])
    with pytest.raises(QuitApplication):
        if target == "form":
            edit_form(screen, "Form", [Field("name", "Name", "")], lambda v: None)
        elif target == "prompt":
            menu.prompt(screen, "Name")
        else:
            choose(screen, "Records", [Item("a", "Alpha")])


def test_form_command_on_nontext_control():
    with pytest.raises(QuitApplication):
        edit_form(Screen([":", "q", "!", "\n"]), "Form",
                  [Field("flag", "Flag", False)], lambda v: None)


def test_global_quit_unwinds_launcher(monkeypatch):
    from ham_lme import selector
    monkeypatch.setattr(selector, "menu_appearance", Appearance)
    screen = Screen(["l", "\n", "\x11", "y"])
    # New -> Configure -> pool selector. No session creation on quit.
    monkeypatch.setattr(menu.curses, "wrapper", lambda fn, *args: fn(screen, *args))
    monkeypatch.setattr(menu, "create_session", lambda *a, **kw: pytest.fail("created session"))
    monkeypatch.setattr(menu, "run", lambda *a, **kw: pytest.fail("started exam"))
    assert menu.launch(None) is None


@pytest.mark.parametrize("exception", [False, True])
def test_terminal_policy_restores_pty_and_signals(exception):
    master, slave = os.openpty()
    try:
        original = termios.tcgetattr(slave)
        original[0] |= termios.IXON | termios.IXOFF | getattr(termios, "IXANY", 0)
        termios.tcsetattr(slave, termios.TCSANOW, original)
        original = termios.tcgetattr(slave)
        signals = (signal.SIGINT, signal.SIGUSR1, signal.SIGUSR2,
                   signal.SIGHUP, signal.SIGQUIT, signal.SIGTERM, signal.SIGTSTP)
        before = {sig: signal.getsignal(sig) for sig in signals}
        def exercise():
            with terminal_policy.terminal_policy(slave):
                current = termios.tcgetattr(slave)
                assert current[0] == original[0] & ~(termios.IXON | termios.IXOFF | getattr(termios, "IXANY", 0))
                assert current[1:6] == original[1:6]
                cc = list(original[6])
                cc[termios.VINTR] = bytes([os.fpathconf(slave, "PC_VDISABLE")])
                assert current[6] == cc
                assert all(signal.getsignal(sig) == signal.SIG_IGN for sig in signals[:3])
                assert all(signal.getsignal(sig) == before[sig] for sig in signals[3:])
                if exception:
                    raise RuntimeError("test unwind")
        if exception:
            with pytest.raises(RuntimeError, match="test unwind"):
                exercise()
        else:
            exercise()
        assert termios.tcgetattr(slave) == original
        assert all(signal.getsignal(sig) == before[sig] for sig in signals)
    finally:
        os.close(slave)
        os.close(master)


def test_nested_terminal_policy_restores_outer_state():
    master, slave = os.openpty()
    try:
        before = termios.tcgetattr(slave)
        handler = signal.getsignal(signal.SIGINT)
        with terminal_policy.terminal_policy(slave):
            outer = termios.tcgetattr(slave)
            with terminal_policy.terminal_policy(slave):
                assert termios.tcgetattr(slave) == outer
            assert termios.tcgetattr(slave) == outer
            assert signal.getsignal(signal.SIGINT) == signal.SIG_IGN
        assert termios.tcgetattr(slave) == before
        assert signal.getsignal(signal.SIGINT) == handler
    finally:
        os.close(slave)
        os.close(master)


def test_flow_control_and_interrupt_keys_reach_reader():
    master, slave = os.openpty()
    try:
        before = termios.tcgetattr(slave)
        with terminal_policy.terminal_policy(slave):
            # Curses uses cbreak; verify the policy survives that transition.
            tty.setcbreak(slave)
            os.write(master, b"\x11\x13\x03")
            received = b""
            while len(received) < 3:
                ready, _, _ = select.select([slave], [], [], 2)
                assert ready, "terminal driver consumed a control key"
                received += os.read(slave, 3 - len(received))
            assert received == b"\x11\x13\x03"
        assert termios.tcgetattr(slave) == before
    finally:
        os.close(slave)
        os.close(master)
