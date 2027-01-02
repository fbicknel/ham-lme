"""Geometry for framed navigation menus, independent of curses and domain data."""

from dataclasses import dataclass, replace
from .terminal_text import clip, pad, wrap, columns
from .box_drawing import UNICODE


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
        max((len(item.display_label) + 6 for item in state.visible), default=0),
        max((len(item.detail) + 4 for item in state.visible), default=0)
        if include_detail else 0,
    ))


def navigation_frame(state, title, height, width, *, relaxed=True, hierarchical=False, fill_width=False, glyphs=UNICODE):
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
            lines.append(MenuLine(y, x, clip(text,usable-x), role))

    count = max(1, len(state.visible))
    footer = ("Up/Down move (j/k) | Right/l open | Left/h back | Enter | Esc/Q | ^Q quit"
              if hierarchical else "Up/Down move | Enter select | Esc/Q back | ^Q quit")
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
            add(start + n, 0, item.display_label, role)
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
    frame_width = usable if fill_width else min(usable, preferred_width(state, title))
    left = (usable - frame_width) // 2
    top = (height - 1 - frame_height) // 2
    inside = frame_width - 2

    def border(y, label="", left_corner=None, right_corner=None):
        left_corner = glyphs.tl if left_corner is None else left_corner
        right_corner = glyphs.tr if right_corner is None else right_corner
        label = clip(" " + label + " ",max(0,inside-2)) if label else ""
        before = (inside - columns(label)) // 2
        add(y, left, left_corner + glyphs.horizontal * before + label +
            glyphs.horizontal * (inside - before - columns(label)) + right_corner, "title")

    def body(y, text="", role="normal"):
        add(y, left, glyphs.vertical)
        add(y, left + 1, pad(text,inside), role)
        add(y, left + frame_width - 1, glyphs.vertical)

    border(top, title)
    for n in range(rows):
        y = top + 1 + n * step
        if n < len(window):
            item = window[n]
            role = ("disabled" if not item.enabled else
                    "selected" if state.offset + n == state.index else "normal")
            body(y, "  " + item.display_label, role)
        else:
            body(y, "  No items")
        if step == 2 and n + 1 < rows:
            body(y + 1)
    separator = top + 2 + (rows - 1) * step
    border(separator, left_corner=glyphs.right_branch, right_corner=glyphs.left_branch)
    body(separator + 1, " " + (state.current.detail if state.current else ""))
    border(separator + 2, left_corner=glyphs.bl, right_corner=glyphs.br)
    if len(state.visible) > page:
        footer = f"{state.index + 1}/{len(state.visible)} | " + footer
    add(height - 1, max(0, (usable - len(footer)) // 2), footer, "canvas")
    return MenuFrame(page, tuple(lines))


def cascade_frame(ancestors, state, title, children, height, width, *, relaxed=True, glyphs=UNICODE):
    """Lay out the active ancestry and a stable, reserved child slot.

    Ancestors and children contain (selection, title) pairs. The width
    plan depends on all possible children, not on the highlighted row.
    Only a depth change or terminal resize can reposition the active panel.
    Drop the oldest ancestors first when there is insufficient room.
    """
    gap = 4
    usable = width - 1
    if height < 7:
        return None

    def sizes(panel):
        selection, label = panel
        return (preferred_width(selection, label, include_detail=False),
                preferred_width(selection, label))

    active = (state, title)
    panels = list(ancestors) + [active]
    limits = [sizes(panel) for panel in panels]
    reserve = None
    if children:
        candidates = [sizes(panel) for panel in children.values()]
        reserve = (max(n[0] for n in candidates), max(n[1] for n in candidates))

    def fits(bounds):
        return sum(n[0] for n in bounds) + gap * (len(bounds) - 1) <= usable

    # If even the active panel and its reserved slot cannot coexist,
    # suppress previews consistently for this width, not per selection.
    if reserve and not fits([limits[-1], reserve]):
        reserve = None
    bounds = limits + ([reserve] if reserve else [])
    while len(panels) > 1 and not fits(bounds):
        panels.pop(0)
        bounds.pop(0)
    if len(bounds) < 2 or not fits(bounds):
        return None

    widths = [n[1] for n in bounds]
    minimums = [n[0] for n in bounds]
    excess = sum(widths) + gap * (len(widths) - 1) - usable
    while excess > 0:
        index = max(range(len(widths)), key=lambda i: widths[i] - minimums[i])
        widths[index] -= 1
        excess -= 1

    active_index = len(panels) - 1
    child = children.get(state.current.key) if state.current and state.current.enabled else None
    if reserve and child is not None:
        panels.append(child)

    x = (usable - sum(widths) - gap * (len(widths) - 1)) // 2
    frames = []
    for index, (selection, label) in enumerate(panels):
        frame = navigation_frame(selection, label, height, widths[index] + 1,
                                 relaxed=relaxed, fill_width=True, glyphs=glyphs)
        entries = [line for line in frame.lines if line.role != "canvas"]
        if not entries:
            return None
        top = min(line.y for line in entries)
        bottom = max(line.y for line in entries)
        if index:
            anchor = frames[-1]["anchor"]
            shift = min(anchor, height - 1 - (bottom - top + 1)) - top
        else:
            shift = 0
        selected_row = next((line.y for line in entries if line.role == "selected"), top)
        frames.append(dict(entries=entries, x=x, shift=shift, width=widths[index],
                           anchor=selected_row + shift, page=frame.page))
        x += widths[index] + gap

    lines = []
    for index, panel in enumerate(frames):
        for line in panel["entries"]:
            role = line.role
            if role == "selected" and index != active_index:
                role = "trail" if index < active_index else "normal"
            y = line.y + panel["shift"]
            text = line.text
            if (text == glyphs.vertical and index + 1 < len(frames)
                    and y == panel["anchor"]
                    and line.x + len(text) == panel["width"]):
                text = glyphs.right_branch
            if index and y == frames[index - 1]["anchor"] and line.x == 0:
                if text == glyphs.vertical:
                    text = glyphs.left_branch
                elif text.startswith(glyphs.tl):
                    text = glyphs.top_branch + text[1:]
                elif text.startswith(glyphs.bl):
                    text = glyphs.bottom_branch + text[1:]
                elif text.startswith(glyphs.right_branch):
                    text = glyphs.cross + text[1:]
            lines.append(replace(line, x=line.x + panel["x"], y=y, role=role, text=text))
        if index + 1 < len(frames):
            lines.append(MenuLine(panel["anchor"], panel["x"] + panel["width"],
                                  glyphs.horizontal * gap, "canvas"))
    page = frames[active_index]["page"]
    guidance = "Up/Down move (j/k) | Right/l open | Left/h back | Enter | Esc/Q | ^Q quit"
    if len(state.visible) > page:
        guidance = f"{state.index + 1}/{len(state.visible)} | " + guidance
    lines.append(MenuLine(height - 1, max(0, (usable - len(guidance)) // 2),
                          guidance[:usable], "canvas"))
    return MenuFrame(page, tuple(lines))


def adjacent_frame(left, left_title, right, right_title, height, width, *,
                   active="left", relaxed=True, glyphs=UNICODE):
    """Two-panel convenience wrapper for the shared cascade renderer."""
    if active == "left":
        if left.current is None:
            return None
        return cascade_frame((), left, left_title, {left.current.key: (right, right_title)},
                             height, width, relaxed=relaxed, glyphs=glyphs)
    return cascade_frame(((left, left_title),), right, right_title, {},
                         height, width, relaxed=relaxed, glyphs=glyphs)

def data_frame(state, title, height, width, *, searchable=True, searching=False,
               informational=False, relaxed=True, glyphs=UNICODE):
    """Frame selection data without changing search, folding or checkbox semantics.

    Keep record lists compact and size against the full population so filtering
    does not move the panel. Short fixed choices may use relaxed spacing.
    """
    if height <= 0 or width <= 1:
        return MenuFrame(1, ())
    usable = width - 1
    lines = []
    parents = {item.parent for item in state.items if item.parent is not None}

    def add(y, x, text, role="normal"):
        if 0 <= y < height and 0 <= x < usable:
            lines.append(MenuLine(y, x, clip(text,usable-x), role))

    def label(item):
        check = ("[x] " if item.key in state.selected else "[ ] ") if state.multiple and not state.control(item) else ""
        indent = "    " if item.parent else "  "
        fold = ("> " if item.key in state.folded else "v ") if item.key in parents else ""
        return check + indent + fold + item.display_label + ("  " + item.detail if item.detail else "")

    def role(item, n):
        return ("disabled" if not item.enabled else
                "selected" if state.offset + n == state.index else "normal")

    search = "Search: " + state.query + ("_" if searching else "")
    count = f"{len(state.visible)}/{len(state.items)} items"
    if state.forward:
        count = f"{len(state.items)-2} options"
    if state.multiple:
        count += f" | {len(state.selected)} selected"
    empty = "No matching items" if searchable else "No items"
    guidance = ("Type to filter | Enter: finish search | Esc: undo search" if searching
                else "Up/Down move (j/k) | Enter or Esc back" if informational
                else "Up/Down move (j/k) | / search | Enter select | Esc back" if searchable
                else "Up/Down move (j/k) | Enter select | Esc back")
    extra = ("Space toggle | a select visible | A clear visible" if state.multiple and not searching
             else "Left/Right fold/expand | Space toggle | + expand all | - collapse all"
             if parents and not searching else "Ctrl-Q quit | :q / :q! outside text editing")
    if not searching and state.forward:
        guidance = "Space toggle | Enter continue | Right/l open | Left/h back"
        extra = "Up/Down (j/k) | a select all | A clear all | Esc back"
    elif not searching and not parents and any(i.opens for i in state.items):
        guidance = "Right/l open | Left/h back | Enter select | Esc back"
        extra = "Up/Down (j/k) | / search" if searchable else "Up/Down (j/k)"
    if height < 8 + int(searchable) or usable < 16:
        # Preserve a usable compact view rather than spending scarce rows on borders.
        start = 1 + int(searchable and height >= 5) if height >= 3 else 0
        reserve = 3 if height >= start + 4 else 1 if height >= start + 2 else 0
        page = max(1, height - start - reserve)
        if start:
            add(0, 0, title, "title")
        if start == 2:
            add(1, 0, search)
        window = state.window(page)
        for n, item in enumerate(window):
            add(start + n, 0, label(item), role(item, n))
        if not window:
            add(start, 0, empty)
        if reserve == 3:
            add(height - 3, 0, count)
            add(height - 2, 0, guidance, "canvas")
            add(height - 1, 0, extra, "canvas")
        elif reserve == 1:
            add(height - 1, 0, guidance, "canvas")
        return MenuFrame(page, tuple(lines))

    available = height - 6 - int(searchable)
    step = 2 if (relaxed and not searchable and
                 2 * max(1, len(state.items)) - 1 <= available) else 1
    page = max(1, (available + step - 1) // step)
    window = state.window(page)
    rows = max(1, len(window))
    frame_height = 4 + int(searchable) + 1 + (rows - 1) * step
    # Use complete row labels/details when room permits, even for wide record lists.
    frame_width = min(usable, max(40, len(title) + 6,
                      max((len(label(item)) + 2 for item in state.items), default=0),
                      len(count) + 2))
    left = (usable - frame_width) // 2
    top = (height - 2 - frame_height) // 2
    inside = frame_width - 2

    def border(y, a, b, caption=""):
        caption = clip(" " + caption + " ",inside-2) if caption else ""
        before = (inside - columns(caption)) // 2
        add(y, left, a + glyphs.horizontal * before + caption +
            glyphs.horizontal * (inside - before - columns(caption)) + b, "title")

    def body(y, text="", style="normal"):
        add(y, left, glyphs.vertical)
        add(y, left+1, pad(text,inside), style)
        add(y, left+frame_width-1, glyphs.vertical)

    border(top, glyphs.tl, glyphs.tr, title)
    start = top + 1
    if searchable:
        # Keep the newest part of a long typed filter visible.
        body(start, "Search: " + (state.query + ("_" if searching else ""))[-max(1, inside-8):])
        start += 1
    for n in range(rows):
        y = start + n * step
        if n < len(window):
            body(y, label(window[n]), role(window[n], n))
        else:
            body(y, empty)
        if step == 2 and n+1 < rows:
            body(y+1)
    separator = start + (rows-1)*step + 1
    border(separator, glyphs.right_branch, glyphs.left_branch)
    body(separator+1, count)
    border(separator+2, glyphs.bl, glyphs.br)
    if len(state.visible) > page:
        guidance = f"{state.index+1}/{len(state.visible)} | " + guidance
    add(height-2, max(0, (usable-len(guidance))//2), guidance, "canvas")
    add(height-1, max(0, (usable-len(extra))//2), extra, "canvas")
    return MenuFrame(page, tuple(lines))


def input_frame(title, rows, focus, offset, height, width, *, guidance,
                error=None, relaxed=True, tail_index=None, short_action=None,
                glyphs=UNICODE):
    """Build a single input panel with a stable width and a visible focused row.

    Each row is a (label/prefix, value) pair. Only the active text input
    clips from the left; never truncate the stored value. An error row is
    reserved for forms, even before validation fails.
    """
    if height <= 0 or width <= 1:
        return MenuFrame(1, ()), offset
    usable = width - 1
    lines = []

    def add(y, x, text, role="normal"):
        if 0 <= y < height and 0 <= x < usable:
            lines.append(MenuLine(y, x, clip(text,usable-x), role))

    def label(n, limit):
        prefix, value = rows[n]
        if short_action is not None and n == len(rows)-1 and len(prefix+value) > limit:
            return short_action
        if n == tail_index and len(prefix+value) > limit:
            prefix = prefix[:max(0, limit-1)]
            value = value[-max(1, limit-len(prefix)):]
        return prefix + value

    def window(page):
        start = max(0, min(offset, len(rows)-page, focus))
        return max(start, focus-page+1)

    # Keep focus visible before allocating rows to a title or guidance.
    if usable < 16 or height < 7 + int(error is not None):
        start = int(height >= 3)
        reserve = min(len(guidance) + int(error is not None),
                      max(0, height-start-1))
        page = max(1, height-start-reserve)
        offset = window(page)
        if start:
            add(0, 0, title, "title")
        for n in range(offset, min(len(rows), offset+page)):
            add(start+n-offset, 0, label(n, usable),
                "selected" if n == focus else "normal")
        foot = ([error] if error is not None else []) + list(guidance)
        for n, line in enumerate(foot[:reserve]):
            add(height-reserve+n, 0, line, "canvas")
        return MenuFrame(page, tuple(lines)), offset

    available = height - len(guidance) - 2 - int(error is not None)
    step = 2 if relaxed and 2*len(rows)-1 <= available else 1
    page = max(1, (available+step-1)//step)
    offset = window(page)
    count = min(page, len(rows)-offset)
    panel_height = 3 + (count-1)*step + int(error is not None)
    # Do not reposition the panel as the learner edits text or changes focus.
    panel_width = min(usable, 72)
    inside = panel_width-2
    left = (usable-panel_width)//2
    top = (height-len(guidance)-panel_height)//2

    def border(y, a, b, caption=""):
        caption = clip(" " + caption + " ",inside-2) if caption else ""
        before = (inside-columns(caption))//2
        add(y, left, a + glyphs.horizontal*before + caption +
            glyphs.horizontal*(inside-before-columns(caption)) + b, "title")

    def body(y, text="", role="normal"):
        add(y, left, glyphs.vertical)
        add(y, left+1, pad(text,inside), role)
        add(y, left+panel_width-1, glyphs.vertical)

    border(top, glyphs.tl, glyphs.tr, title)
    for i, n in enumerate(range(offset, offset+count)):
        y = top+1+i*step
        body(y, label(n, inside), "selected" if n == focus else "normal")
        if step == 2 and i+1 < count:
            body(y+1)
    bottom = top+panel_height-1
    if error is not None:
        body(bottom-1, error, "title" if error else "normal")
    border(bottom, glyphs.bl, glyphs.br)
    for n, line in enumerate(guidance):
        if n == 0 and len(rows) > page:
            line = f"{focus+1}/{len(rows)} | " + line
        add(height-len(guidance)+n, max(0, (usable-len(line))//2), line, "canvas")
    return MenuFrame(page, tuple(lines)), offset


def message_frame(title, messages, offset, height, width, *, guidance,
                  pinned=(), glyphs=UNICODE, roles=None, inset=False):
    """Frame wrapped, scrollable messages with optional fixed input/status rows.

    The returned offset is clamped after resize. Pinned rows have priority
    over message text on tiny terminals; keyboard guidance is on the canvas.
    """
    if height <= 0 or width <= 1:
        return MenuFrame(1, ()), 0
    usable = width - 1
    framed = usable >= 16 and height >= 6 + len(pinned)
    panel_width = min(usable, 72) if framed else usable
    inside = panel_width - 2 if framed else panel_width
    margin = min(2, max(0, (inside - 32) // 2)) if inset and framed else 0
    roles = roles or {}
    wrapped = [(part, roles.get(i, "normal")) for i, message in enumerate(messages)
               for part in wrap(message,inside-2*margin,break_on_hyphens=False)] or [("", "normal")]
    lines = []

    def add(y, x, text, role="normal"):
        if 0 <= y < height and 0 <= x < usable:
            lines.append(MenuLine(y, x, clip(text,usable-x), role))

    if framed:
        page = max(1, height - 3 - len(pinned))
        offset = max(0, min(offset, len(wrapped)-page))
        visible = wrapped[offset:offset+page]
        rows = visible + list(pinned)
        if inset and len(rows) + 2 <= page + len(pinned):
            rows = [("", "normal"), *rows, ("", "normal")]
        panel_height = len(rows)+2
        left = (usable-panel_width)//2
        top = (height-1-panel_height)//2
        caption = clip(" " + title + " ",inside-2)
        before = (inside-columns(caption))//2
        add(top, left, glyphs.tl + glyphs.horizontal*before + caption +
            glyphs.horizontal*(inside-before-columns(caption)) + glyphs.tr, "title")

        for n, (value, role) in enumerate(rows):
            y = top+1+n
            add(y, left, glyphs.vertical)
            if inset:
                add(y, left+1, " " * inside)
                add(y, left+1+margin, value, role)
            else:
                add(y, left+1, pad(value, inside), role)
            add(y, left+panel_width-1, glyphs.vertical)
        add(top+panel_height-1, left,
            glyphs.bl+glyphs.horizontal*inside+glyphs.br, "title")
        footer = True
    else:
        fixed = tuple(pinned[:max(0, height-1)]) if height > 1 else tuple(pinned[:1])
        footer = height >= len(fixed)+2
        page = max(1, height-len(fixed)-int(footer))
        offset = max(0, min(offset, len(wrapped)-page))
        visible = wrapped[offset:offset+page]
        for n, (value, role) in enumerate(fixed):
            add(n, 0, value, role)
        for n, (value, role) in enumerate(visible):
            add(len(fixed)+n, 0, value, role)

    if footer:
        if len(wrapped) > page:
            guidance = f"{offset+1}-{min(offset+page, len(wrapped))}/{len(wrapped)} | " + guidance
        add(height-1, max(0, (usable-len(guidance))//2), guidance, "canvas")
    return MenuFrame(page, tuple(lines)), offset
