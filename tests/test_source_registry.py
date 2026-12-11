"""Registry dispatch and remote acquisition without live network dependencies."""
from contextlib import closing
from dataclasses import replace
from hashlib import sha256
from io import BytesIO

import pytest

from ham_lme import acquisition, database, source_registry as registry, source_stage
from ham_lme.pool_ingest import Assignment, QuestionRecord, SourceRevision

URL = "https://provider.example/questions"
FINAL = "https://provider.example/releases/1"
RAW = b"original remote publication"
Q = QuestionRecord("q1", "1", "Question?", (("A","one"),("B","two"),
                   ("C","three"),("D","four")), "A", "page 1")
P = SourceRevision("provider", "1", "adapter label", (Q,),
                   effective_from="2026-01-01")
CONFIG = registry.RemoteSource("provider", "fixture", URL)


class Response(BytesIO):
    def __init__(self, data=RAW, url=FINAL):
        super().__init__(data)
        self.url = url

    def geturl(self):
        return self.url


def test_registry_projects_existing_ncvec_catalog():
    rows = registry.known_sources()
    assert [r.namespace for r in rows] == ["ncvec:" + s.license_class for s in acquisition.SOURCES]
    assert [r.location for r in rows] == [s.page for s in acquisition.SOURCES]
    assert [r.cycle for r in rows] == [s.cycle for s in acquisition.SOURCES]
    assert all(r.adapter == "ncvec-docx" for r in rows)


def test_known_discovery_dispatch(monkeypatch, tmp_path):
    def discover(source, cache, *, force):
        assert source is acquisition.SOURCES[1]
        assert cache == tmp_path and force
        return {"documents": ["fixture"], "diagrams": []}
    monkeypatch.setattr(acquisition, "discover_cached", discover)
    report = registry.discover_known("ncvec:G", tmp_path, force=True)
    assert report["source"].qualification == "G"
    assert report["candidates"]["documents"] == ["fixture"]


def test_known_stage_dispatch(monkeypatch, tmp_path):
    def pull(path, candidate, cache, **kwargs):
        assert (path, candidate, cache) == (tmp_path/"db", tmp_path/"candidate", tmp_path)
        assert kwargs == {"classes": ("E",), "force": True, "install": False}
        return {"entries": ["fixture"]}
    monkeypatch.setattr(registry.pool_sync, "pull", pull)
    assert registry.stage_known(tmp_path/"db", tmp_path/"candidate", tmp_path,
                                "ncvec:E", force=True) == {"entries": ["fixture"]}


def test_unknown_builtin_does_not_discover(monkeypatch, tmp_path):
    monkeypatch.setattr(acquisition, "discover_cached", lambda *a, **kw: pytest.fail("network"))
    with pytest.raises(ValueError, match="Unknown built-in"):
        registry.discover_known("unknown", tmp_path)


def test_remote_adapter_stage_commit(sample_db, tmp_path):
    def opener(request, *, timeout):
        assert request.full_url == URL and timeout == 60
        return Response()
    def adapter(raw, location):
        assert raw == RAW and location == FINAL
        return P
    candidate = tmp_path/"candidate"
    report = registry.stage_remote(sample_db, candidate, CONFIG, {"fixture":adapter},
                                  assignments=(Assignment("amateur-radio","T"),), opener=opener)
    assert report["source"] == FINAL and report["kind"] == "practice"
    assert report["checksum"] == sha256(RAW).hexdigest()
    with closing(database.connect(sample_db)) as db:
        assert not db.execute("SELECT id FROM content_source WHERE namespace='provider'").fetchall()
    pid = source_stage.commit(sample_db, candidate)
    with closing(database.connect(sample_db)) as db:
        assert db.execute("SELECT source FROM pool WHERE id=?", (pid,)).fetchone()[0] == FINAL
        assert db.execute("SELECT source_checksum FROM generalized_pool_provenance WHERE pool_id=?",
                          (pid,)).fetchone()[0] == sha256(RAW).hexdigest()


@pytest.mark.parametrize("url", ["http://provider.example/a", "file:///etc/passwd",
    "https://user:secret@provider.example/a", "https://provider.example/a#fragment",
    "https://provider.example/a b", "https://provider.example:bad/a", "https://provider.example:0/a",
    "https://provider.example\\@other.example/a"])
def test_invalid_remote_urls_never_open(url):
    with pytest.raises(ValueError):
        registry.fetch_remote(url, opener=lambda *a, **kw: pytest.fail("opened invalid URL"))


@pytest.mark.parametrize("url", ["https://other.example/a", "http://provider.example/a",
                                "https://provider.example:8443/a"])
def test_cross_origin_or_downgrade_rejected(url):
    with pytest.raises(ValueError):
        registry.fetch_remote(URL, opener=lambda *a, **kw: Response(url=url))


def test_redirect_handler_rejects_before_following():
    from urllib.request import Request
    handler = registry.SameOriginRedirect(registry._origin(URL))
    with pytest.raises(ValueError, match="outside configured origin"):
        handler.redirect_request(Request(URL), None, 302, "Found", {}, "https://other.example/a")
    redirected = handler.redirect_request(Request(URL), None, 302, "Found", {}, FINAL)
    assert redirected.full_url == FINAL


@pytest.mark.parametrize("raw", [b"", b"12345"])
def test_empty_and_oversize_rejected(monkeypatch, raw):
    monkeypatch.setattr(registry, "MAX_SOURCE_BYTES", 4)
    with pytest.raises(ValueError, match="Empty or oversized"):
        registry.fetch_remote(URL, opener=lambda *a, **kw: Response(raw))


@pytest.mark.parametrize("config", [replace(CONFIG, adapter="unknown"),
                                    replace(CONFIG, adapter="ncvec-docx"),
                                    replace(CONFIG, namespace="ncvec:T")])
def test_invalid_dispatch_does_not_fetch(sample_db, tmp_path, config):
    with pytest.raises(ValueError):
        registry.stage_remote(sample_db, tmp_path/"candidate", config, {"fixture":lambda *a: P},
                              opener=lambda *a, **kw: pytest.fail("network"))


def test_remote_identity_mismatch_has_no_candidate(sample_db, tmp_path):
    candidate = tmp_path/"candidate"
    with pytest.raises(ValueError, match="identity mismatch"):
        registry.stage_remote(sample_db, candidate, CONFIG,
                              {"fixture":lambda *a: replace(P, source_namespace="other")},
                              opener=lambda *a, **kw: Response())
    assert not candidate.exists()
    with closing(database.connect(sample_db)) as db:
        assert not db.execute("SELECT id FROM content_source WHERE namespace IN ('provider','other')").fetchall()


def test_existing_candidate_is_not_replaced_or_refetched(sample_db, tmp_path):
    candidate = tmp_path/"candidate"
    source_stage.stage(sample_db, candidate, P, RAW)
    before = candidate.read_bytes()
    with pytest.raises(FileExistsError):
        registry.stage_remote(sample_db, candidate, CONFIG, {"fixture":lambda *a: P},
                              opener=lambda *a, **kw: pytest.fail("network"))
    assert candidate.read_bytes() == before


def test_adapter_failure_leaves_database_unmodified(sample_db, tmp_path):
    candidate = tmp_path/"candidate"
    def adapter(*args):
        raise ValueError("invalid source content")
    with pytest.raises(ValueError, match="invalid source content"):
        registry.stage_remote(sample_db, candidate, CONFIG, {"fixture":adapter},
                              opener=lambda *a, **kw: Response())
    assert not candidate.exists()
    with closing(database.connect(sample_db)) as db:
        assert not db.execute("SELECT id FROM content_source WHERE namespace='provider'").fetchall()

@pytest.mark.parametrize("classes", [("G",), ("T","G")])
def test_known_stage_rejects_other_pending_sources(monkeypatch, tmp_path, classes):
    candidate = tmp_path/"candidate"
    candidate.write_text("fixture")
    report = {"entries": [{"license_class": c} for c in classes]}
    monkeypatch.setattr(registry.pool_stage, "review", lambda path: report)
    monkeypatch.setattr(registry.pool_sync, "pull", lambda *a, **kw: pytest.fail("fetch"))
    with pytest.raises(ValueError, match="another source"):
        registry.stage_known(tmp_path/"db", candidate, tmp_path, "ncvec:T")
    assert candidate.read_text() == "fixture"


def test_known_stage_reuses_matching_pending_source(monkeypatch, tmp_path):
    candidate = tmp_path/"candidate"
    candidate.write_text("fixture")
    report = {"entries": [{"license_class": "T"}]}
    monkeypatch.setattr(registry.pool_stage, "review", lambda path: report)
    monkeypatch.setattr(registry.pool_sync, "pull", lambda *a, **kw: pytest.fail("fetch"))
    assert registry.stage_known(tmp_path/"db", candidate, tmp_path, "ncvec:T") == report
