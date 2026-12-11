"""Framed program selection and appearance settings."""
from contextlib import closing
from . import catalog
from .database import connect
from .program_scope import select_program
from .learning_context import read_context
from .appearance import menu_appearance
from .appearance_menu import settings_panel as appearance_panel, edit_appearance
from .selector import Item, MenuPanel, choose


def settings_panel(context, initial=None):
    return MenuPanel("Settings", (
        Item("program",f"Active program: {context.label} >", "Choose program for new Learning examinations"),
        Item("appearance","Appearance >", "Customize menu colors and layout"),
        Item("back","Back"),
    ),initial)


def program_panel(path,context):
    with closing(connect(path)) as db:
        items = tuple(Item(p.code,p.label,p.code) for p in catalog.programs(db))
    return MenuPanel("Select active program",items,context.program_code)


def edit_settings(screen,path,*,ancestors=()):
    initial = None
    while True:
        context = read_context(path)
        panel = settings_panel(context,initial)
        children = {"program":program_panel(path,context),
                    "appearance":appearance_panel(menu_appearance())}
        action = choose(screen,panel.title,panel.items,navigation=True,initial_key=initial,
                        ancestor_panels=ancestors,child_panels=children)
        if action in (None,"back"):
            return None
        initial = action
        lineage = (*ancestors,settings_panel(context,action))
        if action=="appearance":
            edit_appearance(screen,ancestors=lineage)
        elif action=="program":
            child = children[action]
            code = choose(screen,child.title,child.items,navigation=True,
                          initial_key=child.initial_key,ancestor_panels=lineage,
                          parent_panel=lineage[-1])
            if code is not None:
                select_program(path,code)
                # Return to the main menu so its program title and preview refresh.
                return None
