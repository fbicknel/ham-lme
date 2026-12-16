"""Real ncurses windows on an isolated PTY. No desktop or live learner data."""
import curses
import errno
import os
import random
from pathlib import Path
import subprocess
import sys
import termios
from threading import Thread

import pytest

from ham_lme import results_menu, session, tui
from ham_lme.engine import select_questions
from ham_lme.appearance import Appearance, save_appearance
from ham_lme.terminal_policy import interactive_wrapper


class Terminal:
    """Inspect the rendered window before supplying each key to ncurses."""

    def __init__(self, screen, keys):
        self.screen = screen
        self.keys = iter(keys)
        self.frames = []

    def __getattr__(self, name):
        return getattr(self.screen, name)

    def read(self, reader):
        h, w = self.screen.getmaxyx()
        # instr limits bytes. A UTF-8 box edge can consume three per column.
        self.frames.append(b"\n".join(self.screen.instr(y, 0, 4 * w) for y in range(h)))
        if b"Your selection:" in self.frames[-1]:
            self.answer_cells = {}
            for y in range(h):
                for label in (b"Your selection:", b"Correct selection:"):
                    if label in self.screen.instr(y, 0, w):
                        x = next(i for i in range(w) if self.screen.instr(y, i, len(label)) == label)
                        assert self.screen.instr(y, x-2, 2) == b"  "
                        assert self.screen.instr(y, x-3, 3).strip() in (b"|", "│".encode())
                        self.answer_cells[label] = self.screen.inch(y, x)
        key = next(self.keys)
        if isinstance(key, tuple):
            curses.resizeterm(*key)
            return curses.KEY_RESIZE
        curses.ungetch(ord(key))
        return reader()

    def getch(self):
        return self.read(self.screen.getch)

    def get_wch(self):
        return self.read(self.screen.get_wch)


def timed_review(screen, path, questions, discard):
    # This exercise has its own Python process and isolated synthetic database.
    random.seed(2431)
    source = session.create_session(path, questions, name="Review source")
    for pos, question in enumerate(questions):
        wrong = next(k for k, choice in zip("ABCD", question.choices)
                     if choice[0] != question.correct_choice)
        session.submit(path, source, pos, wrong + "C", 1.0)
    original = session.load_attempts(path, source)
    sid = session.review_session(path, source)
    saved = []

    def answer():
        _, shown = session.next_question(path, sid)
        letter = next(k for k, choice in zip("ABCD", shown.choices)
                      if choice[0] == shown.correct_choice)
        return letter + "C"

    def keys():
        yield from answer()
        yield from ":w\n"
        saved.append(session.next_question(path, sid))
        yield from answer()
        assert len(session.load_attempts(path, sid)) == 2
        yield from ":quit\nn\x11\n"
        yield (8, 30)
        yield (24, 80)
        yield from discard

    terminal = Terminal(screen, keys())
    boundary = tui.ExitBoundary(path, sid, True)
    assert tui._run(terminal, path, sid, instant=True, minutes=5, boundary=boundary) == "discarded"
    assert any(b"Resize" in frame for frame in terminal.frames)
    assert screen.getmaxyx() == (24, 80)
    assert len(session.load_attempts(path, sid)) == 2
    boundary.discard()
    assert len(session.load_attempts(path, sid)) == 1
    assert session.next_question(path, sid) == saved[0]

    resumed = Terminal(screen, answer() + ":wq\n")
    checkpoint = tui.ExitBoundary(path, sid, False)
    assert tui._run(resumed, path, sid, minutes=5, boundary=checkpoint,
                    **session.presentation_options(path, sid)) is None
    assert list(resumed.keys) == []
    attempts = session.load_attempts(path, sid)
    assert len(attempts) == 2 and all(a.correct for a in attempts)
    assert not checkpoint.changed()
    assert session.load_attempts(path, source) == original
    return terminal


def confirm_exit(screen, path, questions, palette):
    if palette == "monochrome":
        save_appearance(Appearance(palette))
    sid = session.create_session(path, questions)

    def check_actions():
        h, w = screen.getmaxyx()
        actions = b"[Y] Quit   [N] Cancel"
        for y in range(h):
            row = screen.instr(y, 0, w)
            if actions in row:
                # The border may occupy multiple bytes per terminal cell.
                x = next(i for i in range(w) if screen.instr(y, i, len(actions)) == actions)
                for i in range(len(actions)):
                    reverse = bool(screen.inch(y, x + i) & curses.A_REVERSE)
                    assert reverse == (i >= actions.index(b"[N]"))
                return
        pytest.fail("Missing application exit actions")

    def keys():
        yield from "AC"
        saved = session.load_attempts(path, sid)
        assert len(saved) == 1
        pending = session.next_question(path, sid)
        yield "\x11"
        check_actions()
        yield (8, 30)
        assert b"Esc cancel" in terminal.frames[-1]
        yield (24, 80)
        check_actions()
        yield "\n"
        assert session.next_question(path, sid) == pending
        assert session.load_attempts(path, sid) == saved
        yield "\x11"
        check_actions()
        yield "Y"

    terminal = Terminal(screen, keys())
    boundary = tui.ExitBoundary(path, sid, True)
    assert tui._run(terminal, path, sid, instant=True, boundary=boundary) == "application"
    assert len(session.load_attempts(path, sid)) == 1
    assert not session.session_status(path, sid)["completed"]
    return terminal


def practice_review(screen, path, questions, palette):
    from ham_lme import practice_definition, practice_menu, practice_session as practice

    if palette == "monochrome":
        save_appearance(Appearance(palette))
    day = "2026-12-10"
    definition = practice_definition.create_definition(
        path, "amateur-radio", ("T",), "Terminal practice", synthetic=True,
        fixed_ids=tuple(q.id for q in questions), as_of=day)
    sid = practice._start_fixed(path, definition, as_of=day)

    def keys():
        pending = practice.learner_question(path, sid)
        for command in (":w\n", ":wq\n"):
            yield from command
            assert practice.status(path, sid)["answered"] == 0
            assert practice.learner_question(path, sid) == pending
        for i, question in enumerate(questions):
            assert practice.status(path, sid)["answered"] == i
            assert b"Correct selection:" not in terminal.frames[-1]
            number = next(n for n, (key, _) in enumerate(question.choices, 1)
                          if (key == question.correct_choice) == (i != 0))
            yield from f"{number}\n"
        assert b"Practice | Results" in terminal.frames[-1], terminal.frames[-1]
        assert practice.results(path, sid)["correct"] == 2
        before = path.read_bytes()
        yield from "\nj\n"
        assert b"Question 1" in terminal.frames[-1]
        assert b"Question 2" not in terminal.frames[-1]
        yield "\x1b"
        assert b"Practice | Review answers" in terminal.frames[-1]
        yield from "j\n"
        assert all(f"Question {i}".encode() in terminal.frames[-1] for i in (1, 2, 3))
        yield "\n"
        assert b"Your selection:" in terminal.frames[-1]
        wrong = terminal.answer_cells[b"Your selection:"]
        right = terminal.answer_cells[b"Correct selection:"]
        assert wrong & curses.A_UNDERLINE and right & curses.A_BOLD
        if palette == "monochrome":
            assert not ((wrong | right) & curses.A_COLOR)
        else:
            assert curses.pair_content(curses.pair_number(wrong))[0] == curses.COLOR_RED
            assert curses.pair_content(curses.pair_number(right))[0] == curses.COLOR_GREEN
        yield from "\x1b\x1b\x1b"
        assert b"Practice | Results" in terminal.frames[-1], terminal.frames[-1]
        assert path.read_bytes() == before
        yield "\x1b"

    terminal = Terminal(screen, keys())
    practice_menu.run(terminal, path, sid)
    assert practice.status(path, sid)["completed"]
    return terminal


def exercise(screen, path, scenario):
    questions = select_questions(path, 3, "T", synthetic=True, seed=13,
                                 as_of="2026-12-10", shuffle_answers=False)
    if scenario.startswith("results"):
        palette = scenario.partition("-")[2] or "terminal"
        if palette != "terminal":
            save_appearance(Appearance(palette))
        question = questions[0]
        sid = session.create_session(path, [question])
        wrong = next(k for k, choice in zip("ABCD", question.choices)
                     if choice[0] != question.correct_choice)
        session.submit(path, sid, 0, wrong + "C", 1.0)
        before = path.read_bytes()
        terminal = Terminal(screen, "\nj\n\x1bk\n\n\x1b\x1b\x1b\x1b")
        results_menu.show(terminal, path, sid)
        (dashboard, filters, _, wrong_list, back_to_filters, _, questions_frame,
         detail, returned, filters_again, dashboard_again) = terminal.frames
        assert question.official_id.encode() in wrong_list
        assert b"Inspect answers" in back_to_filters and b"Inspect answers" in filters_again
        assert dashboard_again == dashboard
        assert b"+ correct / - incorrect / ~ mixed / . unanswered" in dashboard
        assert b"Score: 0/1" in dashboard
        assert b"Incorrect, mixed and unanswered" in filters
        assert question.official_id.encode() in questions_frame
        assert b"Your selection: " + wrong.encode() in detail
        assert b"Correct selection:" in detail
        wrong_cell = terminal.answer_cells[b"Your selection:"]
        right_cell = terminal.answer_cells[b"Correct selection:"]
        assert wrong_cell & curses.A_UNDERLINE
        assert right_cell & curses.A_BOLD
        if palette == "monochrome":
            assert not ((wrong_cell | right_cell) & curses.A_COLOR)
        else:
            red, bg = curses.pair_content(curses.pair_number(wrong_cell))
            green, other_bg = curses.pair_content(curses.pair_number(right_cell))
            assert bg == other_bg
            if palette == "terminal":
                assert (red, green, bg) == (curses.COLOR_RED, curses.COLOR_GREEN, -1)
            else:
                assert (red, green) == (210, 120)
                assert bg == curses.pair_content(1)[1]
        assert question.official_id.encode() in returned
        assert path.read_bytes() == before
    elif scenario in ("review-short", "review-long"):
        command = ":q!\n" if scenario == "review-short" else ":quit!\n"
        terminal = timed_review(screen, path, questions, command)
    elif scenario.startswith("practice-"):
        terminal = practice_review(screen, path, questions, scenario.partition("-")[2])
    elif scenario.startswith("exit-"):
        terminal = confirm_exit(screen, path, questions, scenario.partition("-")[2])
    elif scenario == "narrow":
        sid = session.create_session(path, questions)
        terminal = Terminal(screen, "QnQy")
        assert tui._run(terminal, path, sid) is None
        assert b"Resize" in terminal.frames[0]
        assert b"Y save/D undo" in terminal.frames[1]
        assert b"Resize" in terminal.frames[2]
    else:
        sid = session.create_session(path, questions)
        boundary = tui.ExitBoundary(path, sid, True)
        terminal = Terminal(screen, "AC:w\nAC:quit\nn\x11\n:q\ny")
        result = tui._run(terminal, path, sid, instant=True, minutes=5, boundary=boundary)
        assert result == "discarded"
        assert any(b"Progress saved" in frame for frame in terminal.frames)
        assert any(b"Save and quit Test Foundry?" in frame for frame in terminal.frames)
        assert b"Undo changes since last save or resume?" in terminal.frames[-1]
        assert len(session.load_attempts(path, sid)) == 2
        boundary.discard()
        assert len(session.load_attempts(path, sid)) == 1
    assert list(terminal.keys) == []


def drain(master):
    # A full output queue would stop refresh() before the next input.
    try:
        while os.read(master, 8192):
            pass
    except OSError as exc:
        if exc.errno != errno.EIO:  # Linux closes the last slave with EIO.
            raise


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux PTY acceptance")
@pytest.mark.parametrize("scenario,rows,columns", [
    ("practice-terminal", 32, 100), ("practice-monochrome", 32, 100),
    ("exit-terminal", 24, 80), ("exit-monochrome", 24, 80),
    ("review-short", 24, 80), ("review-long", 24, 80),
    ("results-classic", 24, 80), ("results-contemporary", 24, 80),
    ("results-midnight", 24, 80), ("results-monochrome", 24, 80),
    ("results", 32, 100), ("narrow", 8, 30), ("checkpoint", 24, 80),
])
def test_terminal(sample_db, tmp_path, scenario, rows, columns):
    env = dict(os.environ, TERM="xterm-256color", LC_ALL="C.UTF-8",
               XDG_CONFIG_HOME=str(tmp_path / "config"), XDG_DATA_HOME=str(tmp_path / "data"),
               XDG_CACHE_HOME=str(tmp_path / "cache"))
    for name in ("LINES", "COLUMNS", "PYTHONOPTIMIZE"):
        env.pop(name, None)
    master, slave = os.openpty()
    try:
        termios.tcsetwinsize(slave, (rows, columns))
        original = termios.tcgetattr(slave)
        reader = Thread(target=drain, args=(master,), daemon=True)
        reader.start()
        try:
            child = subprocess.run([sys.executable, str(Path(__file__).resolve()), str(sample_db), scenario],
                                   stdin=slave, stdout=slave, stderr=subprocess.PIPE,
                                   env=env, timeout=20, check=False)
            assert child.returncode == 0, child.stderr.decode(errors="replace")
            assert termios.tcgetattr(slave) == original
        finally:
            os.close(slave)
            reader.join(timeout=2)
    finally:
        os.close(master)


if __name__ == "__main__":
    interactive_wrapper(exercise, Path(sys.argv[1]), sys.argv[2])
