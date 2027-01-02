from ham_lme.tui import history_line, retention_lines
from ham_lme.retention_state import RetentionState
from datetime import datetime, timezone


from unittest.mock import Mock
from ham_lme.tui import wrap_lines
from ham_lme.learn_o_meter import QuestionProgress
from ham_lme.meter_display import draw_history_block


def test_visual_history():
    info = dict(presentations=14, incorrect=2, symbols=".||||||.||||||")
    line = history_line(info, progress=QuestionProgress(14, True, True, 6, 2))
    assert line == "History: .||||||.|||||| 75%"
    assert wrap_lines([line], 30)[0] is line
    screen = Mock()
    draw_history_block(screen, 3, 2, line, {"red": (" ", 7)})
    screen.addstr.assert_called_once_with(3, 2 + len(line) + 1, " ", 7)


def test_truncated_history():
    info = dict(presentations=100, incorrect=13, symbols="|"*20)
    evidence = QuestionProgress(100, True, True, 41, 9)
    assert history_line(info, progress=evidence) == "History: __" + "|"*20 + " 82%"
    for width in (25, 26, 38):
        line = history_line(info, width=width, progress=evidence)
        assert len(line) + 2 <= width
        assert "__" in line and line.endswith("82%")
        assert line.band == "green"


def test_blue_and_recovery_do_not_follow_percentage_alone():
    info = dict(presentations=1, symbols="|")
    line = history_line(info, progress=QuestionProgress(1, False, False))
    assert line == "History: | -" and line.band == "blue"
    line = history_line(info, progress=QuestionProgress(1, False, True, 1))
    assert line.endswith("100%") and line.band == "blue"
    line = history_line(dict(presentations=10, symbols="|"*9+"."),
                        progress=QuestionProgress(10, True, False, 9, 1))
    assert line.endswith("90%") and line.band == "red"


def test_retention_lines():
    at = datetime(2026, 1, 1, tzinfo=timezone.utc)
    before = RetentionState(at, 2)
    after = RetentionState(at, 4)
    assert retention_lines((before, after)) == ["Review interval: 2.0 -> 4.0 days", "Next review: 2026-01-05 00:00 UTC"]
    assert "unchanged" in retention_lines((before, before))[0]
    assert retention_lines((None, None)) == []


def test_early_review_explanation():
    at = datetime(2026, 1, 1, tzinfo=timezone.utc)
    state = RetentionState(at, 2.4567)
    lines = retention_lines((state, state), now=at)
    assert lines[0] == "Review interval: 2.5 days (unchanged)"
    assert lines[-1] == "Review not yet due: 2.5 days remaining"
    assert len(retention_lines((state, state), now=state.due_at)) == 2


def test_only_answered_feedback_shows_transition():
    from ham_lme.tui import feedback_lines

    info = dict(status="mastered", level=4, levels=4, prior=None,
                interval=None, presentations=3, symbols="|||")
    before = QuestionProgress(2, False, True, 2)
    after = QuestionProgress(3, False, True, 3)
    for answered in (True, False):
        lines = feedback_lines(info, answered=answered, width=25, graphical=False,
                               progress=after, before=before)
        assert lines[-1].band == "green"
        assert lines[-1].prior == ("blue" if answered else None)
