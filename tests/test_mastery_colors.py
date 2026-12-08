import curses
from unittest.mock import Mock

import pytest
from ham_lme.tui import progress_category, feedback_lines, progress_palette


def test_progress_categories():
    assert progress_category("Progress: [----] 0/4") == "empty"
    assert progress_category("Progress: [##--] 2/4") == "middle"
    assert progress_category("Progress: 6/6") == "full"
    assert progress_category("Progress: invalid") is None


def test_text_only_feedback():
    info = dict(status="reinforcing",level=2,levels=4,prior=None,
                failed_cycles=0,max_cycles=2,interval=4,presentations=1,incorrect=0)
    plain = feedback_lines(info,answered=True,graphical=False)
    visual = feedback_lines(info,answered=True)
    assert visual[:-1] == plain
    assert visual[-1] == "Progress: [##--] 2/4"


@pytest.mark.parametrize("status,progress,expected", [
    ("unseen", "0/4", "unseen"),
    ("reinforcing", "0/4", "empty"),
    ("deferred", "0/4", "empty"),
    ("reinforcing", "1/4", "early"),
    ("reinforcing", "2/4", "middle"),
    ("reinforcing", "3/4", "late"),
    ("mastered", "4/4", "full"),
    ("reinforcing", "1/8", "early"),
    ("reinforcing", "4/8", "middle"),
    ("reinforcing", "6/8", "late"),
])
def test_progress_state_and_fraction(status, progress, expected):
    assert progress_category("Progress: " + progress, status) == expected


@pytest.mark.parametrize("colors,blue,orange,lime", [
    (256, 75, 208, 154),
    (8, curses.COLOR_BLUE, curses.COLOR_YELLOW, curses.COLOR_GREEN),
])
def test_progress_palette_terminal_colors(monkeypatch, colors, blue, orange, lime):
    init = Mock()
    monkeypatch.setattr(curses, "COLORS", colors, raising=False)
    monkeypatch.setattr(curses, "init_pair", init)
    monkeypatch.setattr(curses, "color_pair", lambda n: n << 8)
    palette = progress_palette(1, 2, colors=True)
    assert palette["full"] == 1 and palette["empty"] == 2
    init.assert_any_call(4, blue, -1)
    init.assert_any_call(5, orange, -1)
    init.assert_any_call(3, curses.COLOR_YELLOW, -1)
    init.assert_any_call(6, lime, -1)
    assert len(set(palette.values())) == 6


def test_progress_palette_extended_color_failure(monkeypatch):
    def init(pair, color, background):
        if color >= 8:
            raise curses.error("unsupported color")
    init_mock = Mock(side_effect=init)
    monkeypatch.setattr(curses, "COLORS", 256, raising=False)
    monkeypatch.setattr(curses, "init_pair", init_mock)
    monkeypatch.setattr(curses, "color_pair", lambda n: n << 8)
    palette = progress_palette(1, 2, colors=True)
    init_mock.assert_any_call(5, curses.COLOR_YELLOW, -1)
    init_mock.assert_any_call(6, curses.COLOR_GREEN, -1)
    init_mock.assert_any_call(4, curses.COLOR_BLUE, -1)
    assert palette["early"] == curses.A_BOLD | (5 << 8)


def test_progress_palette_monochrome(monkeypatch):
    init = Mock()
    monkeypatch.setattr(curses, "init_pair", init)
    palette = progress_palette(1, 2)
    init.assert_not_called()
    assert palette["empty"] == 2 and palette["full"] == 1
    assert palette["unseen"] == curses.A_BOLD
