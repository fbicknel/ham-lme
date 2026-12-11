"""Source registry and adapter-based acquisition, with explicit remote policy.

Registry metadata is not an installed source or a qualification assignment.
No dynamic adapter loading or centralized distribution is provided.
"""
from dataclasses import dataclass, replace
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from . import acquisition, pool_stage, pool_sync, source_stage
from .pool_ingest import SourceRevision

from .source_limits import MAX_SOURCE_BYTES


@dataclass(frozen=True)
class KnownSource:
    namespace: str
    adapter: str
    location: str
    cycle: str
    qualification: str


def known_sources():
    """Project the existing NCVEC registry; no duplicate publication dates."""
    return tuple(KnownSource("ncvec:" + s.license_class, "ncvec-docx",
                             s.page, s.cycle, s.license_class)
                 for s in acquisition.SOURCES)


def _known(namespace):
    for entry, source in zip(known_sources(), acquisition.SOURCES):
        if entry.namespace == namespace:
            return entry, source
    raise ValueError("Unknown built-in source: " + str(namespace))


def discover_known(namespace, cache, *, force=False):
    """Use the registered adapter's existing candidate discovery."""
    entry, source = _known(namespace)
    return {"source": entry,
            "candidates": acquisition.discover_cached(source, cache, force=force)}


def stage_known(path, candidate, cache, namespace, *, force=False):
    """Use the existing NCVEC validation/staging contract (not generic JSON)."""
    entry, _ = _known(namespace)
    if Path(candidate).exists() and not force:
        report = pool_stage.review(candidate)
        if [e["license_class"] for e in report["entries"]] != [entry.qualification]:
            raise ValueError("Candidate belongs to another source; review or discard it first")
        return report
    return pool_sync.pull(path, candidate, cache, classes=(entry.qualification,),
                          force=force, install=False)


@dataclass(frozen=True)
class RemoteSource:
    namespace: str
    adapter: str
    url: str


def _origin(url):
    # Explicitly configured HTTPS locations only; reject ambiguous authority,
    # credentials, fragments and control/whitespace characters.
    if not isinstance(url, str) or not url or any(
            c.isspace() or ord(c) < 32 or ord(c) == 127 for c in url):
        raise ValueError("Invalid remote source URL")
    if "\\" in url or "#" in url:
        raise ValueError("Invalid remote source URL")
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or not parsed.hostname
            or parsed.username is not None or parsed.password is not None):
        raise ValueError("Remote source requires HTTPS without credentials")
    port = parsed.port
    if port == 0:
        raise ValueError("Invalid remote source port")
    return parsed.hostname.lower(), 443 if port is None else port


def _same_origin(url, origin):
    if _origin(url) != origin:
        raise ValueError("Remote source redirected outside configured origin")
    return url


class SameOriginRedirect(HTTPRedirectHandler):
    def __init__(self, origin):
        self.origin = origin

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _same_origin(newurl, self.origin)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(request, *, timeout):
    return build_opener(SameOriginRedirect(_origin(request.full_url))).open(
        request, timeout=timeout)


def fetch_remote(url, *, opener=None):
    """Return original bounded bytes and validated final HTTPS location.

    This is a local administrator-configured fetch, not a server-side URL
    fetch service. Do not expose it to untrusted users without network policy.
    """
    origin = _origin(url)
    request = Request(url, headers={"User-Agent": "ham-lme"})
    with (opener or _open)(request, timeout=60) as response:
        final = _same_origin(response.geturl(), origin)
        raw = response.read(MAX_SOURCE_BYTES + 1)
    if not raw or len(raw) > MAX_SOURCE_BYTES:
        raise ValueError("Empty or oversized remote source")
    return raw, final


def _adapter(adapters, key):
    if key == "ncvec-docx":
        raise ValueError("Use the built-in NCVEC acquisition workflow")
    adapter = adapters.get(key)
    if not callable(adapter):
        raise ValueError("Unknown source adapter: " + str(key))
    return adapter


def stage_remote(path, candidate, config, adapters, *, assignments=(), opener=None):
    """Select a trusted adapter explicitly; verify configured source identity.

    The adapter receives exact bytes and final URL. Its normalized record
    asserts kind, divisibility and question identity; transport does not
    establish official status or permission to distribute.
    """
    if not isinstance(config, RemoteSource):
        raise ValueError("Expected remote source configuration")
    if (not isinstance(config.namespace, str) or not config.namespace.strip()
            or config.namespace != config.namespace.strip()
            or config.namespace.startswith("ncvec:")):
        raise ValueError("Invalid or reserved remote source namespace")
    adapter = _adapter(adapters, config.adapter)
    if Path(candidate).exists():
        raise FileExistsError("Candidate exists; review or discard it first")
    if Path(candidate).resolve() == Path(path).resolve():
        raise ValueError("Candidate must not overwrite database")
    raw, final = fetch_remote(config.url, opener=opener)
    source = adapter(raw, final)
    if not isinstance(source, SourceRevision) or source.source_namespace != config.namespace:
        raise ValueError("Remote source identity mismatch")
    # Record the actual document location regardless of the adapter's label.
    source = replace(source, source=final)
    return source_stage.stage(path, candidate, source, raw, assignments=assignments)
