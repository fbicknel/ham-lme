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
from ham_lme.pool_figures import resolve_figures, question_fingerprint

def baseline(db):
    rows = db.execute("SELECT p.id,p.license_class,p.revision,v.source_checksum FROM pool p JOIN pool_provenance v ON v.pool_id=p.id WHERE p.license_class IS NOT NULL ORDER BY p.id")
    return sha256(json.dumps([tuple(r) for r in rows]).encode()).hexdigest()

def changes(db, pool, metadata):
    old = db.execute("""
        SELECT id FROM pool WHERE license_class=? AND synthetic=0
        AND effective_from=? ORDER BY id DESC LIMIT 1
    """, (pool.license_class, metadata["effective_from"])).fetchone()
    previous = {}
    if old:
        previous = {r[0]: (r[1], False) for r in db.execute("""
            SELECT q.official_id,v.checksum FROM question q
            JOIN question_provenance v ON v.question_id=q.id WHERE q.pool_id=?
        """, (old[0],))}
        previous.update({r[0]: (r[1], True) for r in db.execute(
            "SELECT official_id,checksum FROM withdrawn_question WHERE pool_id=?", (old[0],))})
    figures = resolve_figures(pool)
    current = {q.official_id: (question_fingerprint(q, figures), q.withdrawn) for q in pool.questions}
    common = previous.keys() & current.keys()
    return dict(added=sorted(current.keys()-previous.keys()),
                missing=sorted(previous.keys()-current.keys()),
                changed=sorted(k for k in common if previous[k]!=current[k]),
                newly_withdrawn=sorted(k for k in common if not previous[k][1] and current[k][1]),
                unchanged=sum(previous[k]==current[k] for k in common))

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
                                    changes=changes(db, pool, metadata),
                                    active=sum(not q.withdrawn for q in pool.questions),
                                    withdrawn=sum(q.withdrawn for q in pool.questions)))
            if not entries:
                raise ValueError("Empty candidate")
            if len({e["license_class"] for e in entries}) != len(entries):
                raise ValueError("Duplicate candidate class")
        payload = dict(version=1, baseline=before, entries=entries)
        atomic_write(Path(candidate), json.dumps(payload, sort_keys=True).encode())
    return review(candidate)

def _load(candidate):
    try:
        payload = json.loads(Path(candidate).read_text())
        if payload["version"] != 1 or not isinstance(payload["entries"],list) or not payload["entries"]:
            raise ValueError("Invalid candidate")
        seen=set()
        for entry in payload["entries"]:
            raw=base64.b64decode(entry["document"],validate=True)
            if sha256(raw).hexdigest()!=entry["checksum"]:
                raise ValueError("Candidate checksum mismatch")
            code=entry["license_class"]
            if code not in ("T","G","E") or code in seen:
                raise ValueError("Invalid candidate class")
            seen.add(code)
            if not isinstance(entry["metadata"],dict) or set(entry["metadata"])!={"revision","effective_from","effective_to","source"}:
                raise ValueError("Invalid candidate metadata")
            if not isinstance(entry["changes"],dict) or any(type(entry[k]) is not int or entry[k]<0 for k in ("active","withdrawn")):
                raise ValueError("Invalid candidate report")
        if not isinstance(payload["baseline"],str):
            raise ValueError("Invalid candidate baseline")
        return payload
    except (KeyError,TypeError,AttributeError) as exc:
        raise ValueError("Invalid candidate") from exc


def review(candidate):
    payload = _load(candidate)
    return dict(baseline=payload["baseline"], entries=[
        {k:v for k,v in entry.items() if k != "document"} for entry in payload["entries"]])


def commit(path, candidate):
    candidate = Path(candidate)
    payload = _load(candidate)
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
            if (pool.license_class != entry["license_class"]
                    or changes(db,pool,entry["metadata"]) != entry["changes"]
                    or sum(not q.withdrawn for q in pool.questions)!=entry["active"]
                    or sum(q.withdrawn for q in pool.questions)!=entry["withdrawn"]):
                raise ValueError("Candidate review changed; stage again")
            ids.append(install_pool(path, pool, _db=db, **entry["metadata"]))
    candidate.unlink()
    return ids

def discard(candidate):
    Path(candidate).unlink(missing_ok=True)
