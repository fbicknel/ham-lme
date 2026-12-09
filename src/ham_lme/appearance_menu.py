"""Interactive, draft-only appearance editing."""

from dataclasses import replace

from .appearance import LAYOUTS, PALETTES, SPACING, load_appearance, save_appearance
from .selector import Item, MenuPanel, choose


def edit_appearance(screen):
    """Preview settings without changing saved preferences until Save."""
    draft = load_appearance()
    initial = None
    while True:
        action = choose(screen, "Settings | Appearance", [
            Item("palette", f"Color palette: {PALETTES[draft.palette]}", "Choose menu colors"),
            Item("spacing", f"Menu spacing: {SPACING[draft.spacing]}", "Blank rows or compact choices"),
            Item("layout", f"Menu layout: {LAYOUTS[draft.layout]}", "Centered or adjacent panels"),
            Item("preview", "Preview", "Try the current draft appearance"),
            Item("save", "Save", "Apply and persist appearance"),
            Item("cancel", "Cancel", "Discard unsaved changes"),
        ], navigation=True, appearance=draft, initial_key=initial)
        if action in (None, "cancel"):
            return None
        initial = action
        if action == "save":
            save_appearance(draft)
            return None
        if action == "palette":
            value = choose(screen, "Color palette", [
                Item(key, label) for key, label in PALETTES.items()
            ], navigation=True, appearance=draft, initial_key=draft.palette)
            if value is not None:
                draft = replace(draft, palette=value)
        elif action == "spacing":
            value = choose(screen, "Menu spacing", [
                Item(key, label) for key, label in SPACING.items()
            ], navigation=True, appearance=draft, initial_key=draft.spacing)
            if value is not None:
                draft = replace(draft, spacing=value)
        elif action == "layout":
            value = choose(screen, "Menu layout", [
                Item(key, label) for key, label in LAYOUTS.items()
            ], navigation=True, appearance=draft, initial_key=draft.layout)
            if value is not None:
                draft = replace(draft, layout=value)
        elif action == "preview":
            preview_appearance(screen, draft)


def preview_appearance(screen, draft):
    title = "Preview | Enter/Esc return"
    items = (
        Item("new", "New examination >", "Example contextual description"),
        Item("resume", "Resume examination", "Example enabled action"),
        Item("unavailable", "Unavailable action", enabled=False),
        Item("back", "Back to Settings"),
    )
    child = MenuPanel("New examination", (
        Item("configure", "Configure examination"),
        Item("subset", "Start fixed subset"),
        Item("back", "Back"),
    ))
    initial = None
    while True:
        action = choose(screen, title, items, navigation=True, appearance=draft,
                        initial_key=initial, child_panels={"new": child})
        if action != "new":
            return
        initial = action
        choose(screen, child.title, child.items, navigation=True, appearance=draft,
               parent_panel=MenuPanel(title, items, "new"))
