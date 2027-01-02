"""One-column Learning display. The last screen row belongs to the footer."""
import curses
from contextlib import closing

from .database import connect
from .learn_o_meter import learn_o_meter, meter_band, stored_progress
from .session_scope import examination_scope


class LearningMeter:
    """Read the immutable subject scope once and refresh evidence after submissions."""

    def __init__(self, path, sid):
        self.path = path
        scope = examination_scope(path, sid)
        self.ids = {qid for group in scope["memberships"].values() for qid in group} if scope else set()
        self.answered = None
        self.counts = None
        self.history = {}

    def read(self, answered):
        if self.answered != answered:
            with closing(connect(self.path)) as db:
                db.execute("BEGIN")
                # A qualifying first answer establishes initial mastery. Backoff
                # controls recovery, which cannot return a missed item to blue.
                self.history = stored_progress(db, self.ids)
                self.counts = learn_o_meter(self.ids, self.history, mastery_requirement=1)
            self.answered = answered
        return self.counts


class HistoryLine(str):
    """Pre-sized history text with reserved cells for a rating or transition."""

    def __new__(cls, text, band, prior=None):
        line = super().__new__(cls, text)
        line.band = band
        line.prior = prior
        return line


def adjusted_line(info, progress, width, before=None):
    """Keep the score and cell visible, shortening the oldest marks first."""
    scored = progress.credited + progress.failures
    percent = f"{progress.credited / scored:.0%}" if scored else "-"
    band = meter_band(progress)
    prior = meter_band(before)
    if prior in ("unseen", band):
        prior = None
    reserved = 5 if prior else 2  # leading space, optional old block and ->, new block
    suffix = f" {percent}"
    marks = "".join(c for c in info.get("symbols", "")[-20:] if c in ".|")
    room = 22 if width is None else max(0, width - len("History: ") - len(suffix) - reserved)
    if len(marks) > room or progress.encounters > len(marks):
        keep = max(0, room - 2)
        marks = "__"[:room] + (marks[-keep:] if keep else "")
    return HistoryLine(f"History: {marks}{suffix}", band, prior)


def draw_history_block(screen, row, x, line, styles):
    col = x + len(line) + 1
    if line.prior:
        fill, attr = styles[line.prior]
        screen.addstr(row, col, fill, attr)
        screen.addstr(row, col + 1, "->", curses.A_NORMAL)
        col += 3
    fill, attr = styles[line.band]
    screen.addstr(row, col, fill, attr)


def meter_rows(counts, height):
    """Yield (screen row, band, tick) using rounded cumulative boundaries."""
    if height < 10 or not counts.total:
        return
    ticks = {i * height // 10: str(i) for i in range(10)}
    start = cumulative = 0
    for band in ("red", "green", "blue", "unseen"):
        cumulative += getattr(counts, band)
        stop = (2 * height * cumulative + counts.total) // (2 * counts.total)
        # Keep the zero tick red for even one outstanding question. Clamp
        # later boundaries so a second tiny band cannot reuse that row.
        if counts.red:
            stop = max(1, stop)
        for level in range(start, stop):
            yield height - 1 - level, band, ticks.get(level)
        start = stop


def meter_summary(counts):
    """Exact counts remain available even when a band is smaller than a row."""
    return [f"Learn-o-Meter ({counts.total} questions)",
            f"Red {counts.red} | Green {counts.green}",
            f"Blue {counts.blue} | Unseen {counts.unseen}"]


def meter_palette(monochrome):
    if not monochrome and curses.has_colors() and getattr(curses, "COLOR_PAIRS", 0) >= 11:
        try:
            styles = {}
            for pair, (band, foreground, background) in enumerate((
                ("red", curses.COLOR_WHITE, curses.COLOR_RED),
                ("green", curses.COLOR_BLACK, curses.COLOR_GREEN),
                ("blue", curses.COLOR_WHITE, curses.COLOR_BLUE),
                ("unseen", curses.COLOR_WHITE, curses.COLOR_BLACK),
            ), 7):
                curses.init_pair(pair, foreground, background)
                styles[band] = (" ", curses.color_pair(pair))
            return styles
        except curses.error:
            pass
    return {"red": ("!", curses.A_BOLD | curses.A_UNDERLINE),
            "green": ("+", curses.A_REVERSE), "blue": ("~", curses.A_BOLD),
            "unseen": (" ", curses.A_DIM)}


def draw_meter(screen, counts, height, width, styles):
    for row, band, tick in meter_rows(counts, height - 1):
        fill, attr = styles[band]
        try:
            screen.addstr(row, width - 1, tick or fill, attr)
        except curses.error:
            # Resize between getmaxyx and the write. Repaint on the next frame.
            return
