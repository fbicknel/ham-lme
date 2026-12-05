import pytest
from ham_lme.simulation import simulate, compare, validate


def test_cohort_accounting():
    result = simulate(days=8, population=12, daily=3, heterogeneous=True)
    cohorts = result["cohorts"]
    assert [cohorts[g]["interval"] for g in ("hard","medium","easy")] == [2.5,5,10]
    assert sum(c["reviews"] for c in cohorts.values()) == result["reviews"]
    assert sum(c["final_due"] for c in cohorts.values()) == result["final_due"]
    assert sum(c["population"]*c["population_retention"] for c in cohorts.values())/12 == pytest.approx(result["population_retention"])


def test_heterogeneous_comparison():
    result = compare(runs=2, days=4, population=9, daily=2, heterogeneous=True)
    assert set(result["cohort_summary"]["weighted"]) == {"hard","medium","easy"}
    assert result == compare(runs=2, days=4, population=9, daily=2, heterogeneous=True)


def test_heterogeneous_validation():
    assert validate(runs=1, days=3, population=6, heterogeneous=True)["passed"]


def test_nonfinite_interval():
    with pytest.raises(ValueError):
        simulate(learner_interval=float("nan"))
