from datetime import datetime, timezone
from ham_lme.retention import Evidence
from ham_lme.difficulty import summarize
import pytest


def event(session, correct, confidence="C", quality="measured", status="mastered"):
    return Evidence(session,0,datetime.now(timezone.utc),correct,confidence,4,quality,status,4)


def test_first_attempt_per_session():
    result = summarize([event(1,False),event(1,True),event(2,True)])
    assert result["attempts"] == 3
    assert result["sessions"] == 2
    assert result["first_nonqualifying"] == 1
    assert result["difficulty"] == .5


def test_confidence_and_timing():
    result = summarize([event(1,True,"G","unknown"),event(2,True)])
    assert result["first_incorrect"] == 0
    assert result["first_nonqualifying"] == 1
    assert result["measured_first_attempts"] == 1
    assert result["median_first_seconds"] == 4


def test_smoothed_difficulty():
    assert summarize([event(1,False)])["difficulty"] == pytest.approx(2/3)
    assert summarize([event(1,True)])["difficulty"] == pytest.approx(1/3)
    assert summarize([])["difficulty"] == .5


def test_mastery_independent():
    assert summarize([event(1,False,status="mastered")]) == summarize([event(1,False,status="reinforcing")])
