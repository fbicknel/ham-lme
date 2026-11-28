from pathlib import Path
from types import SimpleNamespace
from hashlib import sha256
import pytest
from ham_lme.pool_parser import parse_docx, parse_block
from ham_lme.pool_figures import KNOWN, canonical_figure, resolve_figures, question_fingerprint

def test_aliases():
    assert canonical_figure("E73") == "E7-3"
    assert canonical_figure("e92") == "E9-2"
    assert canonical_figure("t1") == "T-1"

def test_resolve(monkeypatch):
    data = b"figure"
    monkeypatch.setitem(KNOWN, sha256(data).hexdigest(), "E7-3")
    q = parse_block(["E7G01 (A)", "See Figure E73?", "A. One",
                     "B. Two", "C. Three", "D. Four"])
    pool = SimpleNamespace(license_class="E", images={"arbitrary.png": data}, questions=[q])
    figures = resolve_figures(pool)
    assert figures == {"E7-3": data}
    assert question_fingerprint(q, figures) != question_fingerprint(q, {"E7-3": b"changed"})
    pool.images = {}
    with pytest.raises(ValueError, match="Missing figures"):
        resolve_figures(pool)
    pool.images = {"arbitrary.png": b"unknown"}
    with pytest.raises(ValueError, match="Unverified image"):
        resolve_figures(pool)

@pytest.mark.parametrize("prefix,expected", [
    ("2026-2030 Technician", (409, 0, 35, 3)),
    ("General Class Pool", (423, 9, 35, 1)),
    ("2024-2028 Extra", (599, 4, 50, 10)),
])
def test_official_pool(prefix, expected):
    paths = list(Path("data/pool-sources").glob(prefix + "*.docx"))
    if not paths:
        pytest.skip("Official source not installed locally")
    assert len(paths) == 1
    pool = parse_docx(paths[0])
    figures = resolve_figures(pool)
    assert (sum(not q.withdrawn for q in pool.questions),
            sum(q.withdrawn for q in pool.questions),
            len(pool.groups), len(figures)) == expected
    assert all(len(q.choices) == 4 for q in pool.questions if not q.withdrawn)
    assert len({question_fingerprint(q, figures) for q in pool.questions}) == len(pool.questions)
