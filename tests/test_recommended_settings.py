from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ham_lme.recommended import Coverage, next_recommended
from ham_lme.mastery import State, Status
from ham_lme.recommended_settings import save_interval, start_coverage


class IntervalTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "settings" / "recommended-interval"

    def test_default_and_new_segments(self):
        original = start_coverage(self.path)
        self.assertEqual(original, Coverage(8))
        self.assertFalse(self.path.exists())
        for n in (4, 6, 8, 10):
            save_interval(n, self.path)
            fresh = start_coverage(self.path)
            self.assertEqual(fresh.interval, n)
            states = {i: State() for i in range(11)}
            states[11] = State(Status.MASTERED)
            sequence = []
            for _ in range(11):
                q = next_recommended(fresh, states, unseen=range(11), reviews=[11])
                sequence.append(q)
                states[q] = State(Status.MASTERED)
                fresh = fresh.submitted(was_new=q != 11)
            self.assertEqual(sequence.index(1), n)
        self.assertEqual(original.interval, 8)

    def test_invalid_values_and_corrupt_file(self):
        for value in (True, "8", 8.0, 0, -1, 3, 1000):
            with self.assertRaises(ValueError):
                save_interval(value, self.path)
        self.assertFalse(self.path.exists())
        self.path.parent.mkdir()
        for raw in (b"", b"08", b"8\n6", b"\xff", b"8" * 5000):
            self.path.write_bytes(raw)
            with self.assertRaises(ValueError):
                start_coverage(self.path)
            with self.assertRaises(ValueError):
                save_interval(8, self.path)
            self.assertEqual(self.path.read_bytes(), raw)

    def test_failed_replace_preserves_prior_setting(self):
        save_interval(6, self.path)
        with patch("ham_lme.recommended_settings.os.replace", side_effect=OSError):
            with self.assertRaises(OSError):
                save_interval(10, self.path)
        self.assertEqual(start_coverage(self.path).interval, 6)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
