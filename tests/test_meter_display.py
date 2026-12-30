import curses
import unittest
from unittest.mock import Mock, patch

from ham_lme.learn_o_meter import MeterCounts
from ham_lme.meter_display import draw_meter, meter_palette, meter_rows


class MeterDisplayTests(unittest.TestCase):
    def test_example(self):
        rows = list(meter_rows(MeterCounts(5, 5, 1, 9), 20))
        self.assertEqual([b for _, b, _ in rows],
                         ["red"] * 5 + ["green"] * 5 + ["blue"] + ["unseen"] * 9)
        self.assertEqual([(r, t) for r, _, t in rows if t],
                         [(19 - 2*i, str(i)) for i in range(10)])

    def test_empty_tiny_and_resized(self):
        self.assertEqual(list(meter_rows(MeterCounts(0, 0, 0, 0), 20)), [])
        self.assertEqual(list(meter_rows(MeterCounts(1, 0, 0, 0), 9)), [])
        for height in (11, 23, 31, 60):
            rows = list(meter_rows(MeterCounts(1, 1, 1, 0), height))
            self.assertEqual([r for r, _, _ in rows], list(reversed(range(height))))
            self.assertEqual("".join(t for _, _, t in rows if t), "0123456789")
            self.assertFalse(any(b == "unseen" for _, b, _ in rows))

    def test_monochrome_footer_and_resize_race(self):
        screen = Mock()
        styles = meter_palette(True)
        counts = MeterCounts(1, 1, 1, 1)
        draw_meter(screen, counts, 21, 64, styles)
        calls = [c.args for c in screen.addstr.call_args_list]
        self.assertEqual([(y, x) for y, x, _, _ in calls], [(y, 63) for y in reversed(range(20))])
        self.assertTrue({"!", "+", "~", " "} <= {c[2] for c in calls})
        screen.addstr.side_effect = curses.error
        draw_meter(screen, counts, 12, 64, styles)

    def test_color_and_fallback(self):
        with patch.object(curses, "has_colors", return_value=True), \
             patch.object(curses, "COLOR_PAIRS", 16, create=True), \
             patch.object(curses, "init_pair") as init, \
             patch.object(curses, "color_pair", side_effect=lambda n: n):
            self.assertEqual(meter_palette(False)["blue"], (" ", 9))
            init.assert_any_call(9, curses.COLOR_WHITE, curses.COLOR_BLUE)
            init.side_effect = curses.error
            self.assertEqual(meter_palette(False), meter_palette(True))
