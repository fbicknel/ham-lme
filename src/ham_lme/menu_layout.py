"""Geometry for framed navigation menus, independent of curses and domain data."""

from dataclasses import dataclass, replace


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


def preferred_width(state, title, *, include_detail=True):
    return min(72, max(
        32, len(title) + 6,
        max((len(item.label) + 6 for item in state.visible), default=0),
        max((len(item.detail) + 4 for item in state.visible), default=0)
        if include_detail else 0,
    ))


def navigation_frame(state, title, height, width, *, relaxed=True, hierarchical=False):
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
    footer = ("Up/Down move (j/k) | Right/l open | Left/h back | Enter | Esc/Q"
              if hierarchical else "Up/Down move | Enter select | Esc/Q back")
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
    frame_width = min(usable, preferred_width(state, title))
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


def adjacent_frame(left, left_title, right, right_title, height, width, *,
                   active="left", relaxed=True):
    """Render adjacent framed panels, or return None when they cannot fit.

    Only the active panel accepts input. The inactive panel is a preview or
    a record of the parent selection. Preserve choice labels before help text
    when squeezing panels into the available width.
    """
    gap = 4
    available = width - 1 - gap
    left_min = preferred_width(left, left_title, include_detail=False)
    right_min = preferred_width(right, right_title, include_detail=False)
    if height < 7 or available < left_min + right_min:
        return None
    left_width = preferred_width(left, left_title)
    right_width = preferred_width(right, right_title)
    while left_width + right_width > available:
        if left_width - left_min >= right_width - right_min and left_width > left_min:
            left_width -= 1
        else:
            right_width -= 1

    lf = navigation_frame(left, left_title, height, left_width + 1, relaxed=relaxed)
    rf = navigation_frame(right, right_title, height, right_width + 1, relaxed=relaxed)
    left_lines = [line for line in lf.lines if line.role != "canvas"]
    right_lines = [line for line in rf.lines if line.role != "canvas"]
    if not left_lines or not right_lines:
        return None
    x = (width - 1 - left_width - right_width - gap) // 2
    right_x = x + left_width + gap
    anchor = next((line.y for line in left_lines if line.role == "selected"), left_lines[0].y)
    right_top = min(line.y for line in right_lines)
    right_bottom = max(line.y for line in right_lines)
    right_height = right_bottom - right_top + 1
    # Align the submenu beside the highlighted choice when space permits.
    offset = min(anchor, height - 1 - right_height) - right_top
    lines = []
    for side, entries, shift_x, shift_y in (
        ("left", left_lines, x, 0), ("right", right_lines, right_x, offset)
    ):
        for line in entries:
            role = line.role
            if role == "selected" and side != active:
                role = "trail" if side == "left" else "normal"
            text = line.text
            # Join the parent's selected row to the child's left border.
            # Keep an existing corner at the child title row intact.
            if line.y + shift_y == anchor:
                if side == "left" and line.x + len(text) == left_width and text == "|":
                    text = "+"
                elif side == "right" and line.x == 0 and text == "|":
                    text = "+"
            lines.append(replace(line, x=line.x + shift_x,
                                 y=line.y + shift_y, role=role, text=text))
    if right_top + offset <= anchor <= right_bottom + offset:
        lines.append(MenuLine(anchor, x + left_width, "--->", "canvas"))
    current = lf if active == "left" else rf
    # Use the active panel's full keyboard guidance, not a panel-width clip.
    state = left if active == "left" else right
    guidance = "Up/Down move (j/k) | Right/l open | Left/h back | Enter | Esc/Q"
    if len(state.visible) > current.page:
        guidance = f"{state.index + 1}/{len(state.visible)} | " + guidance
    lines.append(MenuLine(height - 1, max(0, (width - 1 - len(guidance)) // 2),
                          guidance[:width - 1], "canvas"))
    return MenuFrame(current.page, tuple(lines))
