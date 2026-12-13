"""Local menu appearance preferences and terminal color roles."""

from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
import curses
import os
import tempfile

import yaml

from .config import config_path


PALETTES = {
    "terminal": "Terminal default",
    "classic": "Classic blue and yellow",
    "contemporary": "Contemporary",
    "midnight": "Midnight",
    "monochrome": "Monochrome",
}
SPACING = {"relaxed": "Relaxed", "compact": "Compact"}
LAYOUTS = {"centered": "Centered", "cascading": "Cascading"}


@dataclass(frozen=True)
class Appearance:
    palette: str = "terminal"
    spacing: str = "relaxed"
    layout: str = "centered"

    def __post_init__(self):
        if not isinstance(self.palette, str) or self.palette not in PALETTES:
            raise ValueError("Unsupported appearance palette")
        if not isinstance(self.spacing, str) or self.spacing not in SPACING:
            raise ValueError("Unsupported menu spacing")
        if not isinstance(self.layout, str) or self.layout not in LAYOUTS:
            raise ValueError("Unsupported menu layout")


def appearance_path():
    # Do not rewrite the learner's manually maintained config.yaml.
    return config_path().with_name("appearance.yaml")


def load_appearance(path=None):
    path = Path(path) if path is not None else appearance_path()
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Appearance()
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid appearance YAML: {exc}") from exc
    if data is None:
        return Appearance()
    if not isinstance(data, dict) or set(data) - {"palette", "spacing", "layout"}:
        raise ValueError("Unsupported appearance configuration fields")
    return Appearance(**data)


def save_appearance(preferences, path=None):
    """Replace only the dedicated preferences file, atomically."""
    path = Path(path) if path is not None else appearance_path()
    if not isinstance(preferences, Appearance):
        raise TypeError("Expected Appearance preferences")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".appearance-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            yaml.safe_dump(asdict(preferences), stream, sort_keys=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def menu_appearance():
    """Keep the menu usable even if the preference file is invalid.

    Settings loads strictly so it can report errors instead of silently
    replacing a malformed or inaccessible preference file.
    """
    try:
        return load_appearance()
    except (ValueError, OSError):
        return Appearance()


def palette_attributes(preferences):
    """Return (role attributes, canvas background attribute or None).

    Use standard colors on basic terminals and extended indices only when
    supported. Never change terminal color definitions. Failure to initialize
    pairs falls back to normal terminal attributes.
    """
    fallback = {"normal": curses.A_NORMAL, "title": curses.A_BOLD,
                "selected": curses.A_REVERSE, "disabled": curses.A_DIM,
                "canvas": curses.A_NORMAL, "trail": curses.A_REVERSE | curses.A_DIM}
    if preferences.palette in ("terminal", "monochrome"):
        return fallback, None

    try:
        if not curses.has_colors():
            return fallback, None
        curses.start_color()
        if curses.COLORS < 8 or curses.COLOR_PAIRS < 5:
            return fallback, None
        blue, yellow = curses.COLOR_BLUE, curses.COLOR_YELLOW
        black, white = curses.COLOR_BLACK, curses.COLOR_WHITE
        cyan = curses.COLOR_CYAN
        pairs = {
            "classic": ((yellow, blue), (yellow, blue), (blue, yellow)),
            "contemporary": ((white, black), (cyan, black), (black, cyan)),
            "midnight": ((white, blue), (yellow, blue), (blue, yellow)),
        }[preferences.palette]
        if curses.COLORS >= 256:
            pairs = {
                "classic": ((227, 18), (227, 18), (18, 227)),
                "contemporary": ((253, 234), (80, 234), (234, 80)),
                "midnight": ((253, 17), (222, 17), (17, 222)),
            }[preferences.palette]
        for number, (foreground, background) in enumerate((*pairs, (white, black)), 1):
            curses.init_pair(number, foreground, background)
        normal, title, selected, canvas = (curses.color_pair(n) for n in (1, 2, 3, 4))
        return {
            "normal": normal,
            "title": title | curses.A_BOLD,
            "selected": selected | curses.A_BOLD,
            "disabled": normal | curses.A_DIM,
            "canvas": canvas,
            "trail": selected | curses.A_DIM,
        }, canvas
    except curses.error:
        return fallback, None


@contextmanager
def navigation_style(screen, preferences):
    """Apply a neutral black canvas while drawing explicitly colored menu panels."""
    attributes, background = palette_attributes(preferences)
    original = None
    if background is not None:
        original = screen.getbkgd()
        screen.bkgdset(" ", background)
    try:
        yield attributes
    finally:
        if original is not None:
            screen.bkgdset(original)


def answer_attributes(attributes, *, terminal_default=False):
    """Keep the panel background and provide distinct monochrome emphasis."""
    normal = attributes["normal"]
    correct, incorrect = normal | curses.A_BOLD, normal | curses.A_UNDERLINE
    fallback = dict(attributes, correct=correct, incorrect=incorrect)
    try:
        if terminal_default:
            if not curses.has_colors():
                return fallback
            curses.start_color()
            curses.use_default_colors()
            panel = -1
        elif attributes.get("canvas"):
            _, panel = curses.pair_content(1)
        else:
            return fallback
        if curses.COLORS < 8 or curses.COLOR_PAIRS < 7:
            return fallback
        # Use the terminal's own red/green on its unknown light or dark background.
        green, red = curses.COLOR_GREEN, curses.COLOR_RED
        if not terminal_default and curses.COLORS >= 256:
            green, red = 120, 210
        curses.init_pair(5, green, panel)
        curses.init_pair(6, red, panel)
        return dict(attributes, correct=curses.color_pair(5) | curses.A_BOLD,
                    incorrect=curses.color_pair(6) | curses.A_BOLD | curses.A_UNDERLINE)
    except curses.error:
        return fallback
