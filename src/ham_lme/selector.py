"""Reusable terminal selection controls, independent of examination content."""
from dataclasses import dataclass, replace
import curses
from .appearance import menu_appearance, navigation_style, answer_attributes
from .menu_layout import cascade_frame, navigation_frame, data_frame, message_frame
from .box_drawing import box_glyphs
from .menu_commands import read_menu_key


@dataclass(frozen=True)
class Item:
    key: str
    label: str
    detail: str = ""
    enabled: bool = True
    parent: str | None = None
    folded: bool = False
    opens: bool = False  # Explicit permission to navigate without Enter.
    shortcut: str | None = None

    @property
    def display_label(self):
        prefix = f"[{self.shortcut}] " if self.shortcut else ""
        return prefix + self.label + (" >" if self.opens else "")


@dataclass(frozen=True)
class MenuPanel:
    """Read-only description of a related navigation menu."""
    title: str
    items: tuple[Item, ...]
    initial_key: str | None = None

    def selection(self):
        return Selection(self.items, initial_key=self.initial_key)


class Selection:
    def __init__(self, items, *, multiple=False, selected=(), initial_key=None, continue_label=None):
        self.items = tuple(items)
        keys = {item.key for item in self.items}
        if len(keys) != len(self.items):
            raise ValueError("Duplicate selection keys")
        self.folded = {i.key for i in self.items if i.folded}
        self.multiple = multiple
        self.selected = set(selected) & {i.key for i in self.items if i.enabled}
        self.forward = self.back = None
        if continue_label:
            if not multiple:
                raise ValueError("Continuation requires multiple selection")
            # Keep control keys disjoint even for imported qualification codes.
            prefix = "@"
            while prefix + "next" in keys or prefix + "back" in keys:
                prefix += "@"
            self.forward, self.back = prefix + "next", prefix + "back"
            self.items += (Item(self.forward, continue_label, opens=True), Item(self.back, "Back"))
        self.query = ""
        self.index = 0
        self.offset = 0
        self.restore(initial_key)

    def restore(self, key):
        """Restore a visible enabled item by identity, or choose the first enabled item."""
        self.index = next((n for n, item in enumerate(self.visible)
                           if item.key == key and item.enabled), 0)
        self.move(0)

    @property
    def visible(self):
        query = self.query.casefold()
        by_key = {i.key: i for i in self.items}
        def expanded(item):
            seen = set()
            while item.parent in by_key and item.parent not in seen:
                if item.parent in self.folded:
                    return False
                seen.add(item.parent)
                item = by_key[item.parent]
            return True
        rows = tuple(i for i in self.items
                     if (query or expanded(i)) and
                     query in f"{i.key} {i.label} {i.detail}".casefold())
        if self.forward and not self.selected:
            return tuple(replace(i, enabled=False) if i.key == self.forward else i for i in rows)
        return rows

    def control(self, item):
        return self.forward is not None and item.key in (self.forward, self.back)

    @property
    def current(self):
        return self.visible[self.index] if self.visible else None

    def search(self, query):
        key = self.current.key if self.current else None
        self.query = query
        self.index = next((n for n, i in enumerate(self.visible) if i.key == key), 0)
        self.offset = 0
        self.move(0)

    def move(self, delta):
        enabled = [n for n, item in enumerate(self.visible) if item.enabled]
        if not enabled:
            self.index = 0
            return
        if delta > 0:
            choices = [n for n in enabled if n > self.index]
            self.index = choices[min(delta, len(choices))-1] if choices else enabled[-1]
        elif delta < 0:
            choices = [n for n in enabled if n < self.index]
            self.index = choices[max(0, len(choices)+delta)] if choices else enabled[0]
        elif self.index not in enabled:
            self.index = enabled[0]

    def fold(self, folded, all_groups=False):
        parents = {i.parent for i in self.items if i.parent is not None}
        current = self.current
        keys = parents if all_groups else ({current.key if current.key in parents else current.parent} & parents if current else set())
        if folded:
            self.folded.update(keys)
        else:
            self.folded.difference_update(keys)
        self.index = next((n for n,i in enumerate(self.visible) if current and i.key == (current.parent if folded and current.parent in keys else current.key)), 0)
        self.move(0)
        return keys

    def toggle(self):
        if self.multiple and self.current and self.current.enabled and not self.control(self.current):
            key = self.current.key
            if key in self.selected:
                self.selected.remove(key)
            else:
                self.selected.add(key)

    def select_all(self):
        if self.multiple:
            self.selected.update(i.key for i in self.visible if i.enabled and not self.control(i))

    def clear_visible(self):
        if self.multiple:
            self.selected.difference_update(i.key for i in self.visible)
            if self.forward and self.current and self.current.key == self.forward:
                self.move(1)

    def window(self, height):
        height = max(1, height)
        self.offset = max(0, min(self.offset, max(0, len(self.visible) - height)))
        if self.index < self.offset:
            self.offset = self.index
        elif self.index >= self.offset + height:
            self.offset = self.index - height + 1
        return self.visible[self.offset:self.offset + height]

    def result(self):
        if self.multiple:
            return tuple(i.key for i in self.items if i.key in self.selected)
        return self.current.key if self.current and self.current.enabled else None


def choose(screen, title, items, *, multiple=False, selected=(), on_fold=None, informational=False,
           navigation=False, initial_key=None, appearance=None,
           parent_panel=None, child_panels=None, ancestor_panels=(), searchable=True, continue_label=None):
    """Return a key or tuple of keys; None means cancelled.

    All selectors use saved or explicit preview appearance. Data selectors
    retain search, inline details, checkboxes and folding. Fixed choices may opt out of search.
    """
    options = dict(multiple=multiple, selected=selected, on_fold=on_fold,
                   informational=informational, navigation=navigation,
                   initial_key=initial_key, searchable=searchable and not navigation,
                   continue_label=continue_label)
    preferences = appearance if appearance is not None else menu_appearance()
    with navigation_style(screen, preferences) as attributes:
        return _choose(screen, title, items, **options, attributes=attributes,
                       relaxed=preferences.spacing == "relaxed",
                       parent_panel=parent_panel, child_panels=child_panels,
                       ancestor_panels=ancestor_panels,
                       cascading=preferences.layout == "cascading")


def _choose(screen, title, items, *, multiple, selected, on_fold, informational,
            navigation, initial_key, attributes=None, relaxed=True,
            parent_panel=None, child_panels=None, ancestor_panels=(), cascading=False, searchable=True, continue_label=None):
    state = Selection(items, multiple=multiple, selected=selected, initial_key=initial_key,
                      continue_label=continue_label)
    if navigation and (multiple or any(i.parent is not None for i in state.items)):
        raise ValueError("Navigation menus must be flat, single-choice menus")
    searching = False
    z_pending = False
    parents = {i.parent for i in state.items if i.parent is not None}
    original_query = ""
    ancestors = ancestor_panels or ((parent_panel,) if parent_panel is not None else ())
    screen.keypad(True)
    glyphs = box_glyphs(screen)
    if (not navigation and not searchable and not multiple and len(state.items) == 1
            and state.items[0].key == "back" and state.items[0].enabled):
        return _notice(screen, title, state.items[0], attributes, glyphs)

    def redraw():
        height, width = screen.getmaxyx()
        screen.erase()

        if navigation:
            frame = None
            if cascading and (ancestors or child_panels):
                frame = cascade_frame(
                    tuple((panel.selection(), panel.title) for panel in ancestors),
                    state, title,
                    {key: (panel.selection(), panel.title)
                     for key, panel in (child_panels or {}).items()},
                    height, width, relaxed=relaxed, glyphs=glyphs)
            if frame is None:
                frame = navigation_frame(state, title, height, width, relaxed=relaxed,
                                         hierarchical=bool(ancestors or child_panels), glyphs=glyphs)
        else:
            frame = data_frame(state, title, height, width, searchable=searchable,
                               searching=searching, informational=informational,
                               relaxed=relaxed, glyphs=glyphs)
        for entry in frame.lines:
            screen.addnstr(entry.y, entry.x, entry.text, len(entry.text), attributes[entry.role])
        page = frame.page
        return page

    while True:
        page = redraw()
        screen.refresh()
        key = read_menu_key(screen, allow_command=not searching, redraw=redraw,
                            attributes=attributes)
        if key is None:
            continue
        if key == curses.KEY_RESIZE:
            continue
        if searching:
            if key in ("\n", "\r", curses.KEY_ENTER):
                searching = False
            elif key == "\x1b":
                state.search(original_query)
                searching = False
            elif key in ("\b", "\x7f", curses.KEY_BACKSPACE):
                state.search(state.query[:-1])
            elif isinstance(key, str) and key.isprintable():
                state.search(state.query + key)
            continue
        if key in ("\x1b", "q", "Q"):
            return None
        if navigation and key in ("L", "F", "P"):
            target = next((i for i in state.visible if i.enabled and i.shortcut == key), None)
            if target is not None:
                return target.key
        if not parents and key in ("h", curses.KEY_LEFT):
            if not navigation or ancestors or any(i.key == "back" for i in state.items):
                return None
            continue
        if not parents and key in ("l", curses.KEY_RIGHT):
            item = state.current
            if item and item.enabled and (item.opens or item.key in (child_panels or {})):
                return state.result()
            continue
        if parents and ((z_pending and key == "a") or
                        (key == " " and not multiple and state.current and state.current.key in parents)):
            current = state.current
            if current:
                folded = (current.key if current.key in parents else current.parent) not in state.folded
                for group in state.fold(folded):
                    if on_fold:
                        on_fold(group, folded)
            z_pending = False
            continue
        if parents and (key in ("h", "l", curses.KEY_LEFT, curses.KEY_RIGHT, "+", "-") or (z_pending and key in ("M", "R"))):
            folded = key in ("h", curses.KEY_LEFT, "M", "-")
            for group in state.fold(folded, all_groups=key in ("+", "-") or (z_pending and key in ("M", "R"))):
                if on_fold:
                    on_fold(group, folded)
            z_pending = False
            continue
        if parents and key == "z":
            z_pending = True
            continue
        z_pending = False
        if key in ("\n", "\r", curses.KEY_ENTER):
            if state.forward:
                if state.current and state.current.key == state.back:
                    return None
                if not state.selected:
                    continue
            result = state.result()
            if result is not None:
                return result
        elif key == "/" and searchable:
            original_query = state.query
            searching = True
        elif key in ("j", curses.KEY_DOWN):
            state.move(1)
        elif key in ("k", curses.KEY_UP):
            state.move(-1)
        elif key == curses.KEY_NPAGE:
            state.move(page)
        elif key == curses.KEY_PPAGE:
            state.move(-page)
        elif key == " ":
            state.toggle()
        elif key == "a":
            state.select_all()
        elif key == "A":
            state.clear_visible()


def _notice(screen, title, item, attributes, glyphs):
    """Read-only acknowledgement with scrollable message text."""
    messages = [title]
    if item.label != "Back":
        messages.append(item.label)
    if item.detail:
        messages.append(item.detail)
    return item.key if _read_report(screen,"Notice",messages,attributes,glyphs) else None


class ResultLines(list):
    """Presentation metadata stays separate from potentially imported prose."""

    def __init__(self, lines=()):
        super().__init__(lines)
        self.roles = {}

    def add(self, text, role):
        self.roles[len(self)] = role
        self.append(text)


def show_report(screen,title,messages,*,enter="Back", opens=False):
    """Display a framed, scrollable, line-oriented report. Enter acknowledges; Esc cancels."""
    screen.keypad(True)
    preferences = menu_appearance()
    with navigation_style(screen, preferences) as attributes:
        inset = isinstance(messages, ResultLines)
        roles = messages.roles if inset else None
        if roles:
            attributes = answer_attributes(attributes, terminal_default=preferences.palette == "terminal")
        return _read_report(screen,title,tuple(messages),attributes,box_glyphs(screen),
                            enter=enter,roles=roles,inset=inset,opens=opens)


def _read_report(screen,title,messages,attributes,glyphs,*,enter="Back",roles=None,inset=False,opens=False):
    offset = 0

    def redraw():
        nonlocal offset
        height, width = screen.getmaxyx()
        screen.erase()
        frame, offset = message_frame(
            title, messages, offset, height, width, roles=roles, inset=inset,
            guidance=f"Up/Down PgUp/PgDn | Enter: {enter} | Esc: Back | Ctrl-Q quit",
            glyphs=glyphs)
        for entry in frame.lines:
            screen.addnstr(entry.y, entry.x, entry.text, len(entry.text), attributes[entry.role])
        return frame.page

    while True:
        page = redraw()
        screen.refresh()
        key = read_menu_key(screen, redraw=redraw, attributes=attributes)
        if key in ("\n", "\r", curses.KEY_ENTER):
            return True
        if key in ("l", curses.KEY_RIGHT) and opens:
            return True
        if key in ("\x1b", "q", "Q", "h", curses.KEY_LEFT):
            return False
        if key in ("j", curses.KEY_DOWN):
            offset += 1
        elif key in ("k", curses.KEY_UP):
            offset -= 1
        elif key == curses.KEY_NPAGE:
            offset += page
        elif key == curses.KEY_PPAGE:
            offset -= page
