"""Geometry for framed navigation menus, independent of curses and domain data."""

from dataclasses import dataclass


@dataclass(frozen=True)
class MenuLine:
    y: int
    x: int
    text: str
    role: str = "normal"


@dataclass(frozen=True)
class MenuFrame:
    page: int
    lines: tuple[MenuLine, ...]


def navigation_frame(state, title, height, width, *, relaxed=True):
    """Build a centered frame; compact or scroll when space is constrained.

    Reserve the final terminal column to avoid curses' lower-right-cell error.
    Data selectors have their own compact, searchable presentation.
    """
    if height <= 0 or width <= 1:
        return MenuFrame(1, ())
    usable = width - 1
    lines = []

    def add(y, x, text, role="normal"):
        if 0 <= y < height and 0 <= x < usable:
            lines.append(MenuLine(y, x, text[:usable - x], role))

    count = max(1, len(state.visible))
    footer = "Up/Down move | Enter select | Esc/Q back"
    if height < 7 or usable < 12:
        # A tiny terminal still permits navigation without overlapping rows.
        page = max(1, height - 2)
        window = state.window(page)
        if height >= 3:
            add(0, 0, title, "canvas")
            start = 1
        else:
            start = 0
        for n, item in enumerate(window):
            role = ("disabled" if not item.enabled else
                    "selected" if state.offset + n == state.index else "normal")
            add(start + n, 0, item.label, role)
        if not window:
            add(start, 0, "No items")
        if height >= 3:
            add(height - 1, 0, footer, "canvas")
        return MenuFrame(page, tuple(lines))

    # The frame needs four non-choice rows: top, separator, help and bottom.
    # A further screen row is reserved for keyboard guidance.
    step = 2 if relaxed and 2 * count + 4 <= height else 1
    page = max(1, (height - 6) // step + 1)
    window = state.window(page)
    rows = max(1, len(window))
    frame_height = 5 + (rows - 1) * step
    frame_width = min(usable, 72, max(
        32, len(title) + 6,
        max((len(item.label) + 6 for item in state.visible), default=0),
        max((len(item.detail) + 4 for item in state.visible), default=0),
    ))
    left = (usable - frame_width) // 2
    top = (height - 1 - frame_height) // 2
    inside = frame_width - 2

    def border(y, label=""):
        label = (" " + label + " ")[:max(0, inside - 2)] if label else ""
        before = (inside - len(label)) // 2
        add(y, left, "+" + "-" * before + label +
            "-" * (inside - before - len(label)) + "+", "title")

    def body(y, text="", role="normal"):
        add(y, left, "|")
        add(y, left + 1, text[:inside].ljust(inside), role)
        add(y, left + frame_width - 1, "|")

    border(top, title)
    for n in range(rows):
        y = top + 1 + n * step
        if n < len(window):
            item = window[n]
            role = ("disabled" if not item.enabled else
                    "selected" if state.offset + n == state.index else "normal")
            body(y, "  " + item.label, role)
        else:
            body(y, "  No items")
        if step == 2 and n + 1 < rows:
            body(y + 1)
    separator = top + 2 + (rows - 1) * step
    border(separator)
    body(separator + 1, " " + (state.current.detail if state.current else ""))
    border(separator + 2)
    if len(state.visible) > page:
        footer = f"{state.index + 1}/{len(state.visible)} | " + footer
    add(height - 1, max(0, (usable - len(footer)) // 2), footer, "canvas")
    return MenuFrame(page, tuple(lines))
