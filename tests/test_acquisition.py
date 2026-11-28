from io import BytesIO
from urllib.error import HTTPError
import pytest
from ham_lme.acquisition import SOURCES, acquire, discover


class Response(BytesIO):
    headers = {"ETag": '"v1"'}
    def geturl(self):
        return SOURCES[0].page


def test_discovery():
    html = '<a href="/downloads/2026-2030%20Pool%20new.docx">new</a><a href="/downloads/2026-2030%20Pool%20old.docx">old</a><a href="/downloads/Diagram%20T-1.jpg">figure</a>'
    result = discover(SOURCES[0], html)
    assert len(result["documents"]) == 2
    assert "new.docx" in result["documents"][0]
    assert len(result["diagrams"]) == 1


def test_missing_candidate():
    with pytest.raises(ValueError):
        discover(SOURCES[0], "<html></html>")


def test_acquisition(tmp_path):
    calls = []
    def opener(request, timeout):
        calls.append(dict(request.header_items()))
        if request.has_header("If-none-match"):
            raise HTTPError(request.full_url, 304, "Not modified", {}, None)
        return Response(b"example")

    url = SOURCES[0].page
    first = acquire(url, tmp_path, opener=opener)
    second = acquire(url, tmp_path, opener=opener)
    third = acquire(url, tmp_path, opener=opener, force=True)
    assert first["changed"]
    assert not second["changed"]
    assert not third["changed"]
    assert "If-none-match" in calls[1]
    assert "If-none-match" not in calls[2]
    assert (tmp_path / "objects" / first["sha256"]).read_bytes() == b"example"


def test_failed_download_retains_cache(tmp_path):
    url = SOURCES[0].page
    first = acquire(url, tmp_path, opener=lambda *a, **kw: Response(b"example"))
    with pytest.raises(ValueError):
        acquire(url, tmp_path, force=True, opener=lambda *a, **kw: Response(b""))
    assert (tmp_path / "objects" / first["sha256"]).read_bytes() == b"example"


def test_legacy_links():
    html = '<a href="/downloads/2023-2027 General Pool.docx">pool</a><a href="http://www.ncvec.org/downloads/G7-1 diagram 2023 Figure G7-1.jpg">figure</a>'
    result = discover(SOURCES[1], html)
    assert result["documents"][0].endswith("2023-2027%20General%20Pool.docx")
    assert result["diagrams"] == ["https://www.ncvec.org/downloads/G7-1%20diagram%202023%20Figure%20G7-1.jpg"]


def test_external_link_rejected():
    with pytest.raises(ValueError):
        discover(SOURCES[1], '<a href="http://example.org/2023-2027-pool.docx">pool</a>')


def test_normalization_idempotent():
    from ham_lme.acquisition import normalize_url
    url = "https://ncvec.org/downloads/Pool%20file.docx"
    assert normalize_url(url) == url
