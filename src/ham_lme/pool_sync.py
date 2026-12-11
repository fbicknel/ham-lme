"""Remote acquisition orchestration for the registered pool cycles."""
from datetime import date, datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit
import re
import sys
from ham_lme.acquisition import SOURCES, acquire, discover_cached
from ham_lme.pool_parser import parse_docx
from ham_lme.pool_stage import stage, review, commit
from .candidate_io import checked_path

DATES = {"T": ("2026-07-01", "2030-06-30"),
         "G": ("2023-07-01", "2027-06-30"),
         "E": ("2024-07-01", "2028-06-30")}

def revision_date(url):
    name = unquote(urlsplit(url).path.rsplit("/", 1)[-1])
    match = re.search(r"([A-Za-z]+)\s+(\d{1,2})\s*,?\s+(20\d{2})\.docx$", name, re.I)
    if not match:
        raise ValueError(f"Undated pool document: {name}")
    month, day, year = match.groups()
    if month.lower() == "sept":
        month = "Sep"
    for fmt in ("%b %d %Y", "%B %d %Y"):
        try:
            return datetime.strptime(" ".join((month, day, year)), fmt).date()
        except ValueError:
            pass
    raise ValueError(f"Invalid revision date: {name}")

def select_document(urls):
    dated = [(revision_date(url), url) for url in urls]
    latest = max(d for d, _ in dated)
    matches = [url for d, url in dated if d == latest]
    if len(matches) != 1:
        raise ValueError("Ambiguous latest pool revision")
    return latest.isoformat(), matches[0]

def pull(path, candidate, cache, *, classes=("T","G","E"), force=False, install=False):
    candidate, cache = checked_path(candidate,path), Path(cache)
    if not classes or len(set(classes)) != len(classes) or not set(classes) <= set(DATES):
        raise ValueError("Invalid pool classes")
    if candidate.exists():
        if not force and not install:
            return review(candidate)
        raise ValueError("Candidate exists; review or discard it before refreshing or installing")
    documents, failures = [], []
    for source in SOURCES:
        if source.license_class not in classes:
            continue
        try:
            print(f"{source.license_class}: discovering official pool...", file=sys.stderr, flush=True)
            links = discover_cached(source, cache, force=force)
            revision, url = select_document(links["documents"])
            print(f"{source.license_class}: acquiring revision {revision}...", file=sys.stderr, flush=True)
            meta = acquire(url, cache, force=force)
            doc = cache/"objects"/meta["sha256"]
            print(f"{source.license_class}: validating document...", file=sys.stderr, flush=True)
            pool = parse_docx(doc)
            if pool.license_class != source.license_class or pool.source_checksum != meta["sha256"]:
                raise ValueError("Source identity mismatch")
            start, end = DATES[source.license_class]
            documents.append((doc, dict(revision=revision, effective_from=start,
                                        effective_to=end, source=url)))
            print(f"{source.license_class}: document validated.", file=sys.stderr, flush=True)
        except Exception as exc:
            failures.append(f"{source.license_class}: {exc}")
    if failures:
        raise ValueError("Pool acquisition failed: " + "; ".join(failures))
    print("Staging validated pools...", file=sys.stderr, flush=True)
    if install:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            fresh = Path(tmp)/"candidate.json"
            stage(path, fresh, documents)
            ids = commit(path, fresh)
        return {"installed": ids}
    return stage(path, candidate, documents)
