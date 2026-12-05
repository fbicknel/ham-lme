from datetime import datetime, timedelta, timezone
from ham_lme.retention import Evidence
from ham_lme.retention_policy import RetentionPolicy
from ham_lme.calibration import calibrate, calibration_report


def test_pre_answer_prediction():
    at = datetime(2026, 1, 1, tzinfo=timezone.utc)
    policy = RetentionPolicy()
    first = Evidence(1, 0, at, True, "C", 1, "measured", "mastered", 4)
    second = Evidence(2, 0, at+timedelta(days=2), False, "C", 1, "measured", "reinforcing", 0)
    third = Evidence(2, 1, at+timedelta(days=2), True, "C", 1, "measured", "mastered", 4)
    assert list(calibrate([first], policy)) == []
    assert list(calibrate([first, second, third], policy)) == [(policy.retention(2, 2), 0)]


def test_empty_calibration(sample_db):
    before = sample_db.read_bytes()
    report = calibration_report(sample_db, RetentionPolicy())
    assert report["count"] == 0
    assert report["brier"] is None
    assert len(report["bins"]) == 10
    assert sample_db.read_bytes() == before
