"""Scoped POSIX terminal and signal policy for interactive curses sessions."""
from contextlib import ExitStack, contextmanager
import curses
import os
import signal
import sys
import termios


def terminal_fd():
    try:
        fd = sys.stdin.fileno()
    except (AttributeError, OSError, ValueError):
        return None
    return fd if os.isatty(fd) else None


@contextmanager
def terminal_policy(fd=None):
    """Disable flow control and interrupt input; restore caller state.

    Keep ISIG, HUP, QUIT, TERM, TSTP and unrelated settings intact.
    Like curses itself, this policy is intended for the main thread.
    """
    if fd is None:
        fd = terminal_fd()
    with ExitStack() as restore:
        if fd is not None:
            original = termios.tcgetattr(fd)
            updated = list(original)
            updated[6] = list(original[6])
            updated[0] &= ~(termios.IXON | termios.IXOFF |
                            getattr(termios, "IXANY", 0))
            disabled = os.fpathconf(fd, "PC_VDISABLE")
            if disabled < 0:
                raise OSError("Terminal does not support disabling VINTR")
            old = original[6][termios.VINTR]
            updated[6][termios.VINTR] = bytes([disabled]) if isinstance(old, bytes) else disabled
            restore.callback(termios.tcsetattr, fd, termios.TCSANOW, original)
            termios.tcsetattr(fd, termios.TCSANOW, updated)
        for name in ("SIGINT", "SIGUSR1", "SIGUSR2"):
            sig = getattr(signal, name, None)
            if sig is not None:
                previous = signal.getsignal(sig)
                restore.callback(signal.signal, sig, previous)
                signal.signal(sig, signal.SIG_IGN)
        yield


def interactive_wrapper(function, *args):
    """Establish policy before curses saves its shell mode."""
    with terminal_policy():
        return curses.wrapper(function, *args)
