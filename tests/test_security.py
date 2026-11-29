from zipfile import ZipFile
from urllib.request import Request
import pytest
from defusedxml.common import DTDForbidden
from ham_lme import pool_parser
from ham_lme.acquisition import OfficialRedirectHandler

def test_docx_rejects_dtd(tmp_path):
    path = tmp_path / "pool.docx"
    with ZipFile(path, "w") as z:
        z.writestr("word/document.xml", '<!DOCTYPE root [<!ENTITY x "test">]><root>&x;</root>')
    with pytest.raises(DTDForbidden):
        pool_parser.parse_docx(path)

def test_docx_expanded_limit(tmp_path, monkeypatch):
    path = tmp_path / "pool.docx"
    with ZipFile(path, "w") as z:
        z.writestr("word/document.xml", "<root/>")
        z.writestr("word/media/image.png", b"x" * 100)
    monkeypatch.setattr(pool_parser, "MAX_DOCX_EXPANDED", 100)
    with pytest.raises(ValueError, match="Oversized DOCX"):
        pool_parser.parse_docx(path)

@pytest.mark.parametrize("url", ["https://example.org/pool.docx", "http://ncvec.org/pool.docx", "https://user@ncvec.org/pool.docx"])
def test_redirect_rejects_unapproved_destination(url):
    handler = OfficialRedirectHandler()
    with pytest.raises(ValueError, match="Unexpected source URL"):
        handler.redirect_request(Request("https://ncvec.org/start"), None, 302, "Found", {}, url)

def test_redirect_allows_official_destination():
    handler = OfficialRedirectHandler()
    request = handler.redirect_request(Request("https://ncvec.org/start"), None, 302, "Found", {}, "https://www.ncvec.org/pool.docx")
    assert request.full_url == "https://www.ncvec.org/pool.docx"
