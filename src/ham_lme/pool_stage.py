"""Persistent local staging; no network access."""
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import base64
import json
from ham_lme.acquisition import atomic_write
from ham_lme.database import connect
from ham_lme.pool_parser import parse_docx
from ham_lme.pool_install import install_pool

def baseline(db):
    rows = db.execute("SELECT p.id,p.license_class,p.revision,v.source_checksum FROM pool p JOIN pool_provenance v ON v.pool_id=p.id ORDER BY p.id")
    return sha256(json.dumps([tuple(r) for r in rows]).encode()).hexdigest()

def stage(path, candidate, documents):
    """Documents are (DOCX path, installation metadata) pairs."""
    with closing(connect(path)) as db:
        db.execute("BEGIN")
        before = baseline(db)
        with TemporaryDirectory() as tmp:
            # Validate against a disposable copy, including conflicts.
            with closing(connect(Path(tmp)/"validation.db")) as copy:
                db.backup(copy)
            entries = []
            for source, metadata in documents:
                raw = Path(source).read_bytes()
                local = Path(tmp)/"source.docx"
                local.write_bytes(raw)
                pool = parse_docx(local)
                install_pool(Path(tmp)/"validation.db", pool, **metadata)
                entries.append(dict(document=base64.b64encode(raw).decode(),
                                    checksum=pool.source_checksum, metadata=metadata,
                                    license_class=pool.license_class,
                                    active=sum(not q.withdrawn for q in pool.questions),
                                    withdrawn=sum(q.withdrawn for q in pool.questions)))
            if not entries:
                raise ValueError("Empty candidate")
            if len({e["license_class"] for e in entries}) != len(entries):
                raise ValueError("Duplicate candidate class")
        payload = dict(version=1, baseline=before, entries=entries)
        atomic_write(Path(candidate), json.dumps(payload, sort_keys=True).encode())
    return review(candidate)

def review(candidate):
    payload = json.loads(Path(candidate).read_text())
    if payload["version"] != 1:
        raise ValueError("Unsupported candidate version")
    return dict(baseline=payload["baseline"], entries=[
        {k:v for k,v in entry.items() if k != "document"} for entry in payload["entries"]])

def commit(path, candidate):
    candidate = Path(candidate)
    payload = json.loads(candidate.read_text())
    if payload["version"] != 1 or not payload["entries"]:
        raise ValueError("Invalid candidate")
    with TemporaryDirectory() as tmp, closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if baseline(db) != payload["baseline"]:
            raise ValueError("Installed baseline changed; stage again")
        ids = []
        for entry in payload["entries"]:
            raw = base64.b64decode(entry["document"], validate=True)
            if sha256(raw).hexdigest() != entry["checksum"]:
                raise ValueError("Candidate checksum mismatch")
            local = Path(tmp)/"source.docx"
            local.write_bytes(raw)
            pool = parse_docx(local)
            ids.append(install_pool(path, pool, _db=db, **entry["metadata"]))
    candidate.unlink()
    return ids

def discard(candidate):
    Path(candidate).unlink(missing_ok=True)
