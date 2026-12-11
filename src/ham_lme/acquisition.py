"""Official source acquisition, independent of installed question records."""
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
import errno
import ssl
import sys
import time
from .terminal_text import safe_print
from http.client import IncompleteRead, RemoteDisconnected
from urllib.parse import urljoin, urlsplit, unquote, quote, urlunsplit
from urllib.request import Request, HTTPRedirectHandler, build_opener


@dataclass(frozen=True)
class Source:
    license_class: str
    cycle: str
    page: str


SOURCES = (
    Source("T", "2026-2030", "https://ncvec.org/index.php/2026-2030-technician-question-pool"),
    Source("G", "2023-2027", "https://ncvec.org/index.php/2023-2027-general-question-pool-release"),
    Source("E", "2024-2028", "https://ncvec.org/index.php/2024-2028-extra-class-question-pool-release"),
)


def official_url(url):
    p = urlsplit(url)
    if p.scheme != "https" or p.hostname not in ("ncvec.org", "www.ncvec.org") or p.username or p.password:
        raise ValueError(f"Unexpected source URL: {url}")
    return url


class OfficialRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        official_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def urlopen(request, *, timeout):
    return build_opener(OfficialRedirectHandler()).open(request, timeout=timeout)


def normalize_url(url):
    """Upgrade legacy official links and encode literal spaces."""
    p = urlsplit(url)
    if p.scheme == "http" and p.hostname in ("ncvec.org", "www.ncvec.org"):
        p = p._replace(scheme="https")
    p = p._replace(path=quote(p.path, safe="/%:@!$&'()*+,;=-._~"),
                   query=quote(p.query, safe="%=&?/:+;,-._~"), fragment="")
    return official_url(urlunsplit(p))


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.links.append(href)


def discover(source, html):
    """Return candidate DOCX and diagram links in publication order.

    NCVEC publishes current revisions above older releases. Selection of a
    candidate for installation requires independent revision validation.
    """
    parser = Links()
    parser.feed(html)
    docs, diagrams = [], []
    for href in parser.links:
        url = urljoin(source.page, href)
        name = unquote(urlsplit(url).path).rsplit("/", 1)[-1].lower()
        if name.endswith(".docx") and source.cycle in name and "pool" in name:
            url = normalize_url(url)
            if url not in docs:
                docs.append(url)
        elif re.search(r"diagram|figure|graphic|svg", name) and name.endswith((".pdf", ".jpg", ".jpeg", ".png", ".zip", ".svg")):
            url = normalize_url(url)
            if url not in diagrams:
                diagrams.append(url)
    if not docs:
        raise ValueError(f"No pool DOCX candidates for {source.license_class}")
    return {"documents": docs, "diagrams": diagrams}


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(data)
            f.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def transient(exc):
    if isinstance(exc, HTTPError):
        return exc.code in {408, 429, 500, 502, 503, 504}
    reason = exc.reason if isinstance(exc, URLError) else exc
    if isinstance(reason, ssl.SSLError):
        return False
    return isinstance(reason, (TimeoutError, ConnectionError, IncompleteRead,
                               RemoteDisconnected)) or (
        isinstance(reason, OSError) and reason.errno in {
            errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ECONNRESET,
            errno.ECONNREFUSED, errno.ETIMEDOUT, errno.EPIPE})


def acquire(url, cache, *, force=False, opener=urlopen):
    """Retry transient transport failures only; never retry invalid content."""
    for attempt in range(1, 4):
        try:
            return _acquire_once(url, cache, force=force, opener=opener)
        except (OSError, IncompleteRead, RemoteDisconnected) as exc:
            if attempt == 3 or not transient(exc):
                raise
            delay = 2 ** (attempt - 1)
            safe_print(f"Download attempt {attempt}/3 failed: {exc}; retrying in {delay}s",
                  file=sys.stderr, flush=True)
            time.sleep(delay)


def _acquire_once(url, cache, *, force=False, opener=urlopen):
    """Fetch a source; retain original bytes and per-URL HTTP provenance."""
    url = normalize_url(url)
    cache = Path(cache)
    record = cache / "urls" / (sha256(url.encode()).hexdigest() + ".json")
    old = json.loads(record.read_text()) if record.exists() else {}
    headers = {"User-Agent": "ham-lme/0.1"}
    blob = cache / "objects" / old.get("sha256", "missing")
    valid = blob.is_file() and sha256(blob.read_bytes()).hexdigest() == old.get("sha256")
    if valid and not force:
        for field, header in (("etag", "If-None-Match"), ("last_modified", "If-Modified-Since")):
            if old.get(field):
                headers[header] = old[field]
    now = datetime.now(timezone.utc).isoformat()
    try:
        with opener(Request(url, headers=headers), timeout=60) as response:
            final_url = official_url(response.geturl())
            data = response.read(64 * 1024 * 1024 + 1)
            if not data or len(data) > 64 * 1024 * 1024:
                raise ValueError("Empty or oversized source")
            digest = sha256(data).hexdigest()
            atomic_write(cache / "objects" / digest, data)
            meta = {"url": url, "final_url": final_url, "sha256": digest,
                    "size": len(data), "etag": response.headers.get("ETag"),
                    "last_modified": response.headers.get("Last-Modified"),
                    "downloaded_at": now, "checked_at": now}
    except HTTPError as exc:
        if exc.code != 304 or not valid or force:
            raise
        meta = {**old, "checked_at": now}
    atomic_write(record, json.dumps(meta, indent=2).encode())
    return {**meta, "changed": meta["sha256"] != old.get("sha256")}


def discover_cached(source, cache, *, force=False, opener=urlopen):
    meta = acquire(source.page, cache, force=force, opener=opener)
    html = (Path(cache) / "objects" / meta["sha256"]).read_text(encoding="utf-8")
    return discover(source, html)
