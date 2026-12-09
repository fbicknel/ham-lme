"""Interactive, draft-only appearance editing."""

from dataclasses import replace

from .appearance import LAYOUTS, PALETTES, SPACING, load_appearance, save_appearance
from .selector import Item, MenuPanel, choose


def settings_panel(draft, initial=None):
    """Describe the real Settings panel for both preview and interaction."""
    return MenuPanel("Settings | Appearance", (
        Item("palette", f"Color palette: {PALETTES[draft.palette]} >", "Choose menu colors"),
        Item("spacing", f"Menu spacing: {SPACING[draft.spacing]} >", "Blank rows or compact choices"),
        Item("layout", f"Menu layout: {LAYOUTS[draft.layout]} >", "Centered or adjacent panels"),
        Item("preview", "Preview >", "Try the current draft appearance"),
        Item("save", "Save", "Apply and persist appearance"),
        Item("cancel", "Cancel", "Discard unsaved changes"),
    ), initial)


def preview_panels(initial=None):
    panel = MenuPanel("Preview | Enter/Esc return", (
        Item("new", "New examination >", "Example contextual description"),
        Item("resume", "Resume examination", "Example enabled action"),
        Item("unavailable", "Unavailable action", enabled=False),
        Item("back", "Back to Settings"),
    ), initial)
    child = MenuPanel("New examination", (
        Item("configure", "Configure examination"),
        Item("subset", "Start fixed subset"),
        Item("back", "Back"),
    ))
    return panel, child


def settings_children(draft):
    children = {
        key: MenuPanel(title, tuple(Item(k, label) for k, label in choices.items()),
                       getattr(draft, key))
        for key, title, choices in (
            ("palette", "Color palette", PALETTES),
            ("spacing", "Menu spacing", SPACING),
            ("layout", "Menu layout", LAYOUTS),
        )
    }
    children["preview"] = preview_panels()[0]
    return children


def edit_appearance(screen, *, ancestors=()):
    """Preview settings without changing saved preferences until Save."""
    draft = load_appearance()
    initial = None
    while True:
        panel = settings_panel(draft, initial)
        children = settings_children(draft)
        action = choose(screen, panel.title, panel.items, navigation=True,
                        appearance=draft, initial_key=initial,
                        ancestor_panels=ancestors, child_panels=children)
        if action in (None, "cancel"):
            return None
        initial = action
        if action == "save":
            save_appearance(draft)
            return None
        lineage = (*ancestors, settings_panel(draft, action))
        if action == "preview":
            preview_appearance(screen, draft, ancestors=lineage)
        elif action in children:
            child = children[action]
            value = choose(screen, child.title, child.items, navigation=True,
                           appearance=draft, initial_key=child.initial_key,
                           parent_panel=lineage[-1], ancestor_panels=lineage)
            if value is not None:
                draft = replace(draft, **{action: value})


def preview_appearance(screen, draft, *, ancestors=()):
    initial = None
    while True:
        panel, child = preview_panels(initial)
        action = choose(screen, panel.title, panel.items, navigation=True,
                        appearance=draft, initial_key=initial,
                        ancestor_panels=ancestors, child_panels={"new": child})
        if action != "new":
            return
        initial = action
        parent = preview_panels(initial)[0]
        choose(screen, child.title, child.items, navigation=True, appearance=draft,
               parent_panel=parent, ancestor_panels=(*ancestors, parent))
