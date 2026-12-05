import random
import pytest
from ham_lme.retention_selection import weighted_sample
from ham_lme.retention_policy import RetentionPolicy


def test_weighted_draw_reproducible_and_distinct():
    weights = {1: 1, 2: 2, 3: 3}
    a = weighted_sample([1, 2, 3], 3, weights, random.Random(42))
    assert a == weighted_sample([1, 2, 3], 3, weights, random.Random(42))
    assert set(a) == set(weights)


def test_weighted_draw_favors_due():
    rng = random.Random(42)
    counts = [0, 0, 0]
    for _ in range(3000):
        counts[weighted_sample([0, 1, 2], 1, {0: 1, 1: 2, 2: 3}, rng)[0]] += 1
    assert counts[0] < counts[1] < counts[2]


def test_invalid_weights():
    with pytest.raises(ValueError):
        RetentionPolicy(overdue_multiplier_cap=0)
