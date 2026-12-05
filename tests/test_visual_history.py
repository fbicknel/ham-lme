from ham_lme.tui import history_line, retention_lines
from ham_lme.retention_state import RetentionState
from datetime import datetime, timezone


def test_visual_history():
    assert history_line(dict(presentations=8, incorrect=2, symbols=".||.||||")) == "History: .||.|||| 6/8 correct (75%)"


def test_truncated_history():
    info = dict(presentations=100, incorrect=13, symbols="|"*20)
    assert history_line(info) == "History: __" + "|"*20 + " 87/100 correct (87%)"
    line = history_line(info, width=38)
    assert len(line) <= 38
    assert "__" in line and line.endswith("87/100 correct (87%)")


def test_retention_lines():
    at = datetime(2026, 1, 1, tzinfo=timezone.utc)
    before = RetentionState(at, 2)
    after = RetentionState(at, 4)
    assert retention_lines((before, after)) == ["Review interval: 2 -> 4 days", "Next review: 2026-01-05 00:00 UTC"]
    assert "unchanged" in retention_lines((before, before))[0]
    assert retention_lines((None, None)) == []
