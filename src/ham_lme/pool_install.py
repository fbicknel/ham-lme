"""Install parsed official pools; never mutate historical questions."""
from contextlib import closing, nullcontext
from datetime import date
from hashlib import sha256
from ham_lme.database import connect
from ham_lme.pool_figures import resolve_figures, canonical_figure, question_fingerprint

def install_pool(path, pool, *, revision, effective_from, effective_to, source, _db=None):
    """Install one validated revision in an explicitly migrated database.

    Return the pool ID. Reinstalling identical source bytes and metadata
    is a no-op; conflicting revision metadata fails closed.
    """
    start = date.fromisoformat(effective_from)
    end = date.fromisoformat(effective_to)
    if start > end or not revision.strip() or not source.strip():
        raise ValueError("Invalid pool metadata")
    figures = resolve_figures(pool)
    ids = [q.official_id for q in pool.questions]
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("Empty pool or duplicate question IDs")
    for q in pool.questions:
        if not q.official_id.startswith(pool.license_class) or q.official_id[:3] not in pool.groups:
            raise ValueError("Invalid question class or group")
        if q.withdrawn:
            if q.choices or q.correct_choice is not None or q.wording is not None:
                raise ValueError("Invalid withdrawn question")
        elif not q.wording or tuple(c[0] for c in q.choices) != tuple("ABCD") or q.correct_choice not in "ABCD" or any(not c[1] for c in q.choices):
            raise ValueError("Invalid active question")
    metadata = (pool.license_class, revision, start.isoformat(), end.isoformat(), source)
    with (closing(connect(path)) if _db is None else nullcontext(_db)) as db:
        if _db is None:
            with db:
                db.execute("BEGIN IMMEDIATE")
                return install_pool(path, pool, revision=revision, effective_from=effective_from, effective_to=effective_to, source=source, _db=db)
        old = db.execute("""
            SELECT p.id, p.license_class, p.revision, p.effective_from,
                   p.effective_to, p.source
            FROM pool p JOIN pool_provenance v ON v.pool_id=p.id
            WHERE v.source_checksum=?
        """, (pool.source_checksum,)).fetchone()
        if old:
            if tuple(old)[1:] != metadata:
                raise ValueError("Source already installed with different metadata")
            return old["id"]
        # Historical insertion must not silently bypass an existing review chain.
        if db.execute("""
            SELECT 1 FROM pool p
            JOIN question q ON q.pool_id=p.id
            JOIN instructional_question a ON a.question_id=q.id
            WHERE p.license_class=? AND p.synthetic=0
        """, (pool.license_class,)).fetchone() and db.execute("""
            SELECT 1 FROM pool WHERE license_class=? AND synthetic=0
            AND effective_from>?
        """, (pool.license_class,start.isoformat())).fetchone():
            raise ValueError("Install official pool revisions chronologically when instructional associations exist")
        pid = db.execute("""
            INSERT INTO pool(license_class,revision,effective_from,effective_to,source,synthetic)
            VALUES(?,?,?,?,?,0)
        """, metadata).lastrowid
        db.execute("INSERT INTO pool_provenance(pool_id,source_checksum) VALUES(?,?)",
                   (pid, pool.source_checksum))
        for key, data in figures.items():
            db.execute("INSERT INTO pool_figure VALUES(?,?,?,?)",
                       (pid, key, sha256(data).hexdigest(), data))
        for q in pool.questions:
            digest = question_fingerprint(q, figures)
            if q.withdrawn:
                db.execute("INSERT INTO withdrawn_question VALUES(?,?,?)",
                           (pid, q.official_id, digest))
                continue
            refs = ",".join(canonical_figure(ref) for ref in q.figures) or None
            qid = db.execute("""
                INSERT INTO question(pool_id,official_id,wording,correct_choice,shuffle_safe,figure)
                VALUES(?,?,?,?,?,?)
            """, (pid,q.official_id,q.wording,q.correct_choice,int(q.shuffle_safe),refs)).lastrowid
            db.executemany("INSERT INTO choice VALUES(?,?,?)",
                           [(qid, letter, wording) for letter, wording in q.choices])
            db.execute("INSERT INTO question_provenance VALUES(?,?,?)",
                       (qid,digest,q.citation))
        from .instruction_reconcile import reconcile
        reconcile(db, pid)
        return pid
