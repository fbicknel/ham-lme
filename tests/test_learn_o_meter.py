from unittest import TestCase

from ham_lme.learn_o_meter import MeterCounts, QuestionProgress, adjusted_progress, learn_o_meter


class LearnOMeterTests(TestCase):
    def test_perfect_history_includes_first_confirmation(self):
        for m in (1, 3, 5):
            for n in range(1, m + 3):
                with self.subTest(m=m, n=n):
                    evidence = QuestionProgress(n, False, n >= m)
                    result = learn_o_meter(["g"], {"g": evidence}, m)
                    expected = MeterCounts(0, 0, 1, 0) if n <= m + 1 else MeterCounts(0, 1, 0, 0)
                    self.assertEqual(result, expected)

    def test_first_miss_practice_recovery_and_freebies(self):
        miss, drill, success = (False, False), (True, False), (True, True)
        events = [miss, drill, drill, miss, drill, drill, drill, success]
        for end in range(1, len(events)):
            progress = adjusted_progress(events[:end], False)
            self.assertEqual((progress.credited, progress.failures), (0, 1))
            self.assertEqual(learn_o_meter([1], {1: progress}, 1), MeterCounts(1, 0, 0, 0))
        for extra in range(4):
            progress = adjusted_progress(events + [drill] * extra, True)
            self.assertEqual((progress.credited, progress.failures), (1 + extra, 1))
            expected = MeterCounts(0, 1, 0, 0) if extra == 3 else MeterCounts(1, 0, 0, 0)
            self.assertEqual(learn_o_meter([1], {1: progress}, 1), expected)

    def test_high_average_cannot_override_relapse(self):
        events = [(True, True)] * 10 + [(False, False), (False, False)]
        progress = adjusted_progress(events, False)
        self.assertEqual((progress.credited, progress.failures), (10, 1))
        self.assertEqual(learn_o_meter([1], {1: progress}, 1).red, 1)
        events.append((True, True))
        self.assertEqual(learn_o_meter([1], {1: adjusted_progress(events, True)}, 1).green, 1)
        events.extend([(False, False), (True, True)])
        self.assertEqual(adjusted_progress(events, True).failures, 2)

    def test_initial_learning_before_mastery(self):
        p = adjusted_progress([(True, False), (True, True)], True)
        self.assertEqual((p.credited, p.failures), (1, 0))
        self.assertEqual(learn_o_meter([1], {1: p}, 1).blue, 1)

    def test_refocus_shared_identity_and_population(self):
        history = {"shared": QuestionProgress(2, True, False)}
        general = ["g", "shared"]
        technician = ["t", "shared"]
        before = learn_o_meter(general, history, 3)
        history["t"] = QuestionProgress(1, False, False)
        self.assertEqual(learn_o_meter(general, history, 3), before)
        self.assertEqual(learn_o_meter(general + technician, history, 3), MeterCounts(1, 0, 1, 1))
        history["shared"] = QuestionProgress(7, True, True, 4, 1)
        self.assertEqual(learn_o_meter(general, history, 3), MeterCounts(0, 1, 0, 1))

    def test_example_and_missing_history(self):
        history = {i: QuestionProgress(2, True, False) for i in range(5)}
        history.update({i: QuestionProgress(5, False, True) for i in range(5, 10)})
        history[10] = QuestionProgress(1, False, False)
        history[11] = QuestionProgress(0, False, False)
        result = learn_o_meter(range(20), history, 3)
        self.assertEqual(result, MeterCounts(5, 5, 1, 9))
        self.assertEqual(result.total, 20)
        self.assertEqual(learn_o_meter([], history, 3).total, 0)

    def test_unmastered_after_introductory_window(self):
        evidence = QuestionProgress(6, False, False)
        self.assertEqual(learn_o_meter([1], {1: evidence}, 3), MeterCounts(1, 0, 0, 0))

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            learn_o_meter([], {}, 0)
        for invalid in ((-1, False, False), (0, True, False), (0, False, True)):
            with self.assertRaises(ValueError):
                QuestionProgress(*invalid)
