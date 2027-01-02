import unittest

from ham_lme.mastery import Policy, State, Status, transition
from ham_lme.recommended import Coverage, next_recommended


class RecommendedTests(unittest.TestCase):
    def test_new_first_and_bounded_gaps_even_under_pressure(self):
        for interval in (2, 4, 6, 8):
            states = {i: State() for i in range(100)}
            states[100] = State(Status.REINFORCING)
            states[101] = State(Status.MASTERED)
            coverage = Coverage(interval)
            firsts = []
            for pos in range(1, 81):
                qid = next_recommended(coverage, states, unseen=range(100), reviews=[101])
                old = states[qid]
                if old.status == Status.UNSEEN:
                    firsts.append(pos)
                else:
                    self.assertLessEqual(old.due or 0, pos)
                states[qid] = transition(old, False, "G", pos, Policy(max_cycles=None))
                coverage = coverage.submitted(was_new=old.status == Status.UNSEEN)
            self.assertEqual(firsts[0], 1)
            self.assertLessEqual(max(b-a for a, b in zip(firsts, firsts[1:])), interval)
            self.assertLess(80-firsts[-1], interval)

    def test_review_backlog_resume_and_repeated_reads(self):
        states = {1: State(), 2: State(Status.MASTERED)}
        def pick(c):
            return next_recommended(c, states, unseen=[1], reviews=[2])
        checkpoint = Coverage(5, answered=4, last_new=1)
        self.assertEqual([pick(checkpoint), pick(checkpoint)], [2, 2])
        self.assertEqual(pick(checkpoint.submitted(was_new=False)), 1)

    def test_new_can_fill_spacing_without_shortening_it(self):
        states = {1: State(Status.REINFORCING, due=5), 2: State(), 3: State(Status.MASTERED)}
        def pick(pos):
            return next_recommended(Coverage(8, pos-1, 1), states, unseen=[2],
                                    reviews=[], fallback=[3])
        self.assertEqual(pick(4), 2)
        self.assertEqual(pick(5), 1)

    def test_exhaustion_and_invalid_candidates(self):
        states = {1: State(Status.DEFERRED), 2: State(Status.REINFORCING, due=9),
                  3: State(Status.MASTERED), 4: State()}
        self.assertEqual(next_recommended(Coverage(5), states, unseen=[99, 1, 2, 3],
                                          reviews=[1, 2, 3]), 3)
        self.assertIsNone(next_recommended(Coverage(5), states, unseen=[], reviews=[99, 4]))
        self.assertEqual(next_recommended(Coverage(5), states, unseen=[], reviews=[],
                                          fallback=[3]), 3)

    def test_oldest_ready_recovery_after_reserved_position(self):
        states = {1: State(Status.REINFORCING, due=5), 2: State(Status.REINFORCING, due=3),
                  3: State()}
        c = Coverage(4, 4, 1)
        self.assertEqual(next_recommended(c, states, unseen=[3], reviews=[]), 3)
        self.assertEqual(next_recommended(c.submitted(was_new=True), states,
                                          unseen=[], reviews=[]), 2)

    def test_invalid_state(self):
        for args in [(1,), (True,), (3, -1), (4, 2, 3), (3, 1, -1)]:
            with self.assertRaises(ValueError):
                Coverage(*args)
        with self.assertRaises(ValueError):
            Coverage(4).submitted(was_new=1)
