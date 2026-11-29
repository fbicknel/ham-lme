from types import SimpleNamespace

import pytest

from ham_lme.tui import evaluation_border


@pytest.mark.parametrize("x,width", [(2,36), (43,35)])
@pytest.mark.parametrize("attr", [0, 123, 456])
def test_evaluation_border(x, width, attr):
    cells = {}
    screen = SimpleNamespace(addstr=lambda y, col, ch, style:
                             cells.__setitem__((y, col), (ch, style)))
    evaluation_border(screen, x, width, 12, attr)
    expected = {(y, col) for y in range(11)
                for col in range(x-1, x+width+1)
                if y in (0, 10) or col in (x-1, x+width)}
    assert set(cells) == expected
    assert all(style == attr for ch, style in cells.values())
    assert all(isinstance(ch, str) and len(ch) == 1 for ch, style in cells.values())

@pytest.mark.parametrize("encoding,attr,expected", [
    ("UTF-8", 0, "┌┐└┘─│"),
    ("UTF-8", 123, "██████"),
    ("ascii", 123, "++++-|"),
])
def test_border_glyphs(encoding, attr, expected):
    cells = {}
    screen = SimpleNamespace(encoding=encoding, addstr=lambda y,x,ch,style: cells.__setitem__((y,x),ch))
    evaluation_border(screen, 2, 5, 12, attr)
    assert "".join(cells[p] for p in [(0,1),(0,7),(10,1),(10,7),(0,2),(1,1)]) == expected
