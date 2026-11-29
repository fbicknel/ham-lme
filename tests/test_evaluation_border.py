from types import SimpleNamespace

import pytest

from ham_lme.tui import evaluation_border


@pytest.mark.parametrize("x,width", [(2,36), (43,35)])
@pytest.mark.parametrize("attr", [0, 123, 456])
def test_evaluation_border(x, width, attr):
    cells = {}
    screen = SimpleNamespace(addch=lambda y, col, ch, style:
                             cells.__setitem__((y, col), (ch, style)))
    evaluation_border(screen, x, width, 12, attr)
    expected = {(y, col) for y in range(11)
                for col in range(x-1, x+width+1)
                if y in (0, 10) or col in (x-1, x+width)}
    assert set(cells) == expected
    assert all(style == attr for ch, style in cells.values())
