import curses
import unittest
from unittest.mock import Mock, patch

from ham_lme.learn_o_meter import MeterCounts, QuestionProgress
from ham_lme.meter_display import adjusted_line, draw_history_block, draw_meter, meter_palette, meter_rows, meter_summary


class MeterDisplayTests(unittest.TestCase):
    def test_small_red_band_and_exact_counts(self):
        counts = MeterCounts(2, 100, 50, 248)
        rows = list(meter_rows(counts, 46))
        self.assertEqual(rows[0], (45, "red", "0"))
        self.assertEqual(sum(b == "red" for _, b, _ in rows), 1)
        self.assertEqual(meter_summary(counts), [
            "Learn-o-Meter (400 questions)", "Red 2 | Green 100", "Blue 50 | Unseen 248"])
        recovered = list(meter_rows(MeterCounts(0, 102, 50, 248), 46))
        self.assertEqual(recovered[0], (45, "green", "0"))
        self.assertEqual(rows[1:], recovered[1:])

    def test_single_miss_with_other_tiny_bands(self):
        for height in (10, 11, 23, 46, 100):
            rows = list(meter_rows(MeterCounts(1, 1, 1, 997), height))
            self.assertEqual([r for r, _, _ in rows], list(reversed(range(height))))
            self.assertEqual(rows[0][1:], ("red", "0"))
            self.assertEqual(rows[1][1], "unseen")

    def test_rating_changes_and_single_blocks(self):
        blue = QuestionProgress(2, False, True, 2, 0)
        green = QuestionProgress(3, False, True, 3, 0)
        red = QuestionProgress(4, True, False, 3, 1)
        recovered = QuestionProgress(5, True, True, 4, 1)
        for old, new, expected in (
            (None, blue, (None, "blue")),
            (None, red, (None, "red")),
            (blue, green, ("blue", "green")),
            (blue, red, ("blue", "red")),
            (green, red, ("green", "red")),
            (red, recovered, ("red", "green")),
            (green, recovered, (None, "green")),
            (red, red, (None, "red")),
        ):
            line = adjusted_line({"symbols": "|||"}, new, 25, old)
            self.assertEqual((line.prior, line.band), expected)

    def test_transition_reserves_cells_before_truncating_marks(self):
        old = QuestionProgress(99, True, True, 75, 24)
        new = QuestionProgress(100, True, False, 75, 25)
        for width in (25, 26, 32, 40):
            line = adjusted_line({"symbols": "|" * 19 + "."}, new, width, old)
            self.assertTrue(line.endswith(". 75%"))
            screen = Mock()
            draw_history_block(screen, 4, 2, line, meter_palette(True))
            col = 2 + len(line) + 1
            self.assertEqual([c.args[:3] for c in screen.addstr.call_args_list],
                             [(4, col, "+"), (4, col + 1, "->"), (4, col + 3, "!")])
            self.assertLess(col + 3, 2 + width)

    def test_newer_symbols_still_fit_cached_rating(self):
        old = QuestionProgress(2, False, True, 2)
        new = QuestionProgress(3, False, True, 3)
        line = adjusted_line({"symbols": "|" * 20}, new, 25, old)
        self.assertLessEqual(len(line) + 5, 25)
        self.assertTrue(line.endswith("100%"))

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
