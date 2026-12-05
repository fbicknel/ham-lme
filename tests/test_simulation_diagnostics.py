from io import StringIO
from ham_lme.simulation import simulate, compare, print_comparison


def test_daily_full_coverage():
    result = simulate(days=10, population=5, daily=5)
    assert result["max_presentation_gap_days"] == 1
    assert result["population_retention"] == 1
    assert result["due_successes"] + result["due_failures"] == result["due_selected"]
    assert result["due_discharged"] <= result["due_selected"]


def test_constrained_coverage():
    result = simulate(days=3, population=10, daily=1)
    assert result["max_presentation_gap_days"] == 3
    assert 0 < result["population_retention"] < 1
    assert result["max_due_streak_days"] <= 3
    assert result["p95_final_overdue_days"] <= result["max_overdue_days"]


def test_text_comparison():
    report = compare(runs=2, days=3, population=5, daily=2)
    stream = StringIO()
    print_comparison(report, stream)
    assert "population_retention" in stream.getvalue()
    assert "uniform" in stream.getvalue()
    assert "weighted" in stream.getvalue()
