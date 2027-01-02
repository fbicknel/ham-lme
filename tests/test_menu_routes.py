"""Keyboard regression checks using the real selector and renderer."""
import curses
import unittest
from unittest.mock import patch

from ham_lme.appearance import Appearance
from ham_lme.selector import Item, choose, show_report


class Screen:
    encoding = "utf-8"

    def __init__(self, keys, width=80):
        self.keys = iter(keys)
        self.frames = []
        self.width = width

    def getmaxyx(self):
        return 18, self.width

    def get_wch(self):
        return next(self.keys)

    def keypad(self, *args):
        pass

    def refresh(self):
        pass

    def erase(self):
        self.frames.append([])

    def addnstr(self, y, x, text, n, *args):
        assert 0 <= y < 18 and x + len(text[:n]) < self.width
        self.frames[-1].append(text[:n])


class TestRoutes(unittest.TestCase):
    def setUp(self):
        style = patch("ham_lme.selector.menu_appearance", return_value=Appearance())
        style.start()
        self.addCleanup(style.stop)

    def test_dynamic_and_protected_rows(self):
        for right, left in (("l", "h"), (curses.KEY_RIGHT, curses.KEY_LEFT)):
            for nav in (True, False):
                items = [Item("delete", "Delete >"), Item("disabled", "Disabled", enabled=False, opens=True),
                         Item("pick", "Choose", opens=True), Item("back", "Back")]
                self.assertEqual(choose(Screen([right, "j", right]), "Menu", items, navigation=nav), "pick")
                self.assertIsNone(choose(Screen([right, left]), "Menu", items, navigation=nav))
                self.assertIsNone(choose(Screen([right, "q"]), "Confirm",
                                         [Item("confirm", "Confirm")], searchable=False))

    def test_selection_controls(self):
        items = [Item("@next", "First"), Item("@back", "Second"), Item("empty", "Empty", enabled=False)]
        for key in ("l", curses.KEY_RIGHT, "\n"):
            screen = Screen(["a", "j", "j", " ", key])
            result = choose(screen, "Qualifications", items, multiple=True, searchable=False,
                            continue_label="Select examination type")
            self.assertEqual(result, ("@next", "@back"))
            frame = "".join(screen.frames[-1])
            self.assertIn("Select examination type >", frame)
            self.assertIn("Back", frame)
            self.assertEqual(frame.count("[x]"), 2)
            self.assertEqual(frame.count("[ ]"), 1)
            self.assertIn("3 options | 2 selected", frame)

    def test_empty_selection_cannot_advance_and_back_is_explicit(self):
        def pick(keys):
            return choose(Screen(keys, 40), "Qualifications", [Item("T", "Tech")],
                          multiple=True, searchable=False, continue_label="Select examination type")
        self.assertEqual(pick(["\n", " ", "\n"]), ("T",))
        self.assertIsNone(pick([" ", "j", "j", "\n"]))
        self.assertIsNone(pick(["a", "j", "A", "l", "\n"]))

    def test_search_fold_and_reports(self):
        self.assertEqual(choose(Screen(["/", "h", "l", "\n", "l"]), "Search",
                                [Item("x", "Other"), Item("y", "hl", opens=True)]), "y")
        items = [Item("group", "Group", folded=True), Item("child", "Child", parent="group")]
        self.assertEqual(choose(Screen(["l", "j", "\n"]), "Tree", items), "child")
        self.assertTrue(show_report(Screen(["l"]), "Summary", [], opens=True))
        self.assertFalse(show_report(Screen(["l", "h"]), "Confirm", [], enter="Continue"))
