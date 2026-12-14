import curses
from types import SimpleNamespace

import pytest

from ham_lme import appearance, results_menu
from ham_lme.menu_layout import message_frame


def test_result_margins_do_not_change_other_reports():
    for inset in (True, False):
        frame, _ = message_frame("Title", ["Example"], 20, 24, 80, guidance="", inset=inset)
        top = frame.lines[0]
        row = next(line for line in frame.lines if line.text.strip() == "Example")
        assert row.x - top.x == (3 if inset else 1)
        assert row.y - top.y == (2 if inset else 1)


@pytest.mark.parametrize("height,width", [(8, 42), (4, 14)])
def test_answer_style_follows_wrapping_and_scrolling(height, width):
    frame, offset = message_frame("Title", ["intro", "word " * 90 + "end"], 500,
                                  height, width, guidance="Back", inset=True,
                                  roles={1: "incorrect"})
    assert offset > 0
    body = [row for row in frame.lines if row.role == "incorrect"]
    assert len(body) == frame.page
    assert body[-1].text.rstrip().endswith("end")


@pytest.mark.parametrize("category", ["Learning", "Practice"])
def test_answer_roles_follow_positions_not_imported_text(category, monkeypatch):
    monkeypatch.setattr(results_menu, "articles_for_question", lambda *args: [])
    question = SimpleNamespace(official_id="Q", revision="1", wording="Which?",
                               choices=(("a", "One"), ("b", "Two"), ("c", "Three"),
                                        ("d", "Four [correct]")), id=1, figure=None)
    p = SimpleNamespace(question=question, position=0, selected=(1, 2), correct_positions=(2, 3),
                        correct=False, confidence="C", assisted=False)
    reports = []
    results_menu.detail(None, None, category, p, report=lambda screen, title, lines: reports.append(lines))
    lines, = reports
    assert [lines.roles[i] for i in range(len(lines)-4, len(lines))] == [
        "incorrect", "correct", "correct", "normal"]
    assert lines[-4].endswith("[selected]")
    assert lines[-3].endswith("[selected, correct]")
    assert lines[-2].endswith("[correct]")


def test_monochrome_answer_roles():
    roles = appearance.answer_attributes({"normal": curses.A_NORMAL, "canvas": curses.A_NORMAL})
    assert roles["correct"] & curses.A_BOLD
    assert roles["incorrect"] & curses.A_UNDERLINE


@pytest.mark.parametrize("colors", [8, 256])
def test_answer_colors_preserve_panel_background(monkeypatch, colors):
    pairs = {}
    monkeypatch.setattr(curses, "COLOR_PAIRS", 8, raising=False)
    monkeypatch.setattr(curses, "COLORS", colors, raising=False)
    monkeypatch.setattr(curses, "pair_content", lambda index: (3, 4))
    monkeypatch.setattr(curses, "init_pair", lambda n, fg, bg: pairs.update({n: (fg, bg)}))
    monkeypatch.setattr(curses, "color_pair", lambda n: n << 8)
    roles = appearance.answer_attributes({"normal": 256, "canvas": 1024})
    assert pairs[5][1] == pairs[6][1] == 4
    assert pairs[5][0] != pairs[6][0]
    assert roles["correct"] != roles["incorrect"]


def test_default_answer_colors_fall_back_when_background_unsupported(monkeypatch):
    monkeypatch.setattr(curses, "has_colors", lambda: True)
    monkeypatch.setattr(curses, "start_color", lambda: None)

    def unsupported():
        raise curses.error("no default background")

    monkeypatch.setattr(curses, "use_default_colors", unsupported)
    roles = appearance.answer_attributes({"normal": curses.A_NORMAL}, terminal_default=True)
    assert roles["correct"] == curses.A_BOLD
    assert roles["incorrect"] == curses.A_UNDERLINE
