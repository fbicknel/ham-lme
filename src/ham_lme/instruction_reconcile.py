"""Carry forward exact instructional associations within a pool class."""
from collections import defaultdict
from .instruction_exchange import fingerprint


def reconcile(db, pool_id):
    """Run inside the caller's installation transaction."""
    previous = db.execute("""
        SELECT p.id FROM pool p JOIN pool n ON n.id=?
        WHERE p.license_class=n.license_class AND p.synthetic=0
        AND p.id<n.id AND p.effective_from<=n.effective_from
        ORDER BY p.effective_from DESC,p.id DESC LIMIT 1
    """, (pool_id,)).fetchone()
    if previous is None:
        return
    links = db.execute("""
        SELECT a.revision_id,q.id,q.official_id FROM instructional_question a
        JOIN question q ON q.id=a.question_id WHERE q.pool_id=?
    """, (previous[0],)).fetchall()
    # An unresolved association must survive a further pool replacement.
    pending = db.execute("""
        SELECT c.revision_id,q.id,q.official_id
        FROM instructional_reconciliation c
        JOIN question q ON q.id=c.old_question_id
        LEFT JOIN instructional_association_review v
          ON v.revision_id=c.revision_id AND v.old_question_id=c.old_question_id
          AND v.pool_id=c.pool_id
        WHERE c.pool_id=? AND c.status IN ('changed','ambiguous','missing')
          AND v.id IS NULL
    """, (previous[0],)).fetchall()
    pending_keys = {(r[0],r[1]) for r in pending}
    links = list(dict.fromkeys(tuple(r) for r in [*links,*pending]))
    if not links:
        return
    source_counts = defaultdict(int)
    for q in db.execute("SELECT id FROM question WHERE pool_id=? AND withdrawn=0", (previous[0],)):
        source_counts[fingerprint(db,q["id"])] += 1
    matches = defaultdict(list)
    by_id = {}
    for q in db.execute("SELECT id,official_id FROM question WHERE pool_id=? AND withdrawn=0", (pool_id,)):
        matches[fingerprint(db,q["id"])].append(q["id"])
        by_id[q["official_id"]] = q["id"]
    withdrawn = {r[0] for r in db.execute(
        "SELECT official_id FROM withdrawn_question WHERE pool_id=?", (pool_id,))}
    for revision, old, official in links:
        digest = fingerprint(db,old)
        candidates = matches[digest]
        target = None
        if official in withdrawn:
            status = "withdrawn"
        elif candidates and source_counts[digest] > 1:
            status = "ambiguous"
        elif len(candidates) == 1 and (revision,old) in pending_keys:
            status, target = "changed", candidates[0]
        elif len(candidates) == 1:
            status, target = "carried", candidates[0]
            db.execute("INSERT OR IGNORE INTO instructional_question VALUES (?,?)", (revision,target))
        elif len(candidates) > 1:
            status = "ambiguous"
        elif official in by_id:
            status, target = "changed", by_id[official]
        else:
            status = "missing"
        db.execute("INSERT INTO instructional_reconciliation VALUES (?,?,?,?,?)",
                   (revision,old,pool_id,status,target))


def pending_reviews(path):
    """List unresolved associations, including old and proposed question identities."""
    from contextlib import closing
    from .database import connect
    with closing(connect(path)) as db:
        return [dict(r) for r in db.execute("""
            SELECT c.*, r.title, r.article_id, r.revision,
                   q.official_id, q.wording AS old_wording,
                   n.wording AS proposed_wording, p.revision AS pool_revision
            FROM instructional_reconciliation c
            JOIN instructional_revision r ON r.id=c.revision_id
            JOIN question q ON q.id=c.old_question_id
            JOIN pool p ON p.id=c.pool_id
            LEFT JOIN question n ON n.id=c.new_question_id
            LEFT JOIN instructional_association_review v
              ON v.revision_id=c.revision_id AND v.old_question_id=c.old_question_id
              AND v.pool_id=c.pool_id
            WHERE c.status IN ('changed','ambiguous','missing') AND v.id IS NULL
            ORDER BY c.pool_id,c.revision_id,c.old_question_id
        """)]


def resolve_review(path, revision_id, old_question_id, pool_id, *,
                   target_question_id=None, reviewer, notes):
    """Accept an explicit target or reject the association; never change article review."""
    from contextlib import closing
    from .database import connect
    if not reviewer.strip() or not notes.strip():
        raise ValueError("Reviewer and notes are required")
    key = (revision_id, old_question_id, pool_id)
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""
            SELECT status FROM instructional_reconciliation
            WHERE revision_id=? AND old_question_id=? AND pool_id=?
        """, key).fetchone()
        if row is None or row[0] not in ('changed','ambiguous','missing'):
            raise ValueError("Association does not require review")
        if db.execute("""
            SELECT 1 FROM instructional_association_review
            WHERE revision_id=? AND old_question_id=? AND pool_id=?
        """, key).fetchone():
            raise ValueError("Association already reviewed")
        if target_question_id is not None:
            if not db.execute("""SELECT 1 FROM question q WHERE q.id=? AND q.withdrawn=0
                    AND (q.pool_id=? OR EXISTS (SELECT 1 FROM source_revision_member m
                        WHERE m.pool_id=? AND m.question_id=q.id AND m.status IN ('active','deprecated')))
                    AND NOT EXISTS (SELECT 1 FROM source_revision_member m
                        WHERE m.pool_id=? AND m.question_id=q.id AND m.status IN ('retired','archived'))""",
                              (target_question_id,pool_id,pool_id,pool_id)).fetchone():
                raise ValueError("Target must be an active question in the destination pool")
            db.execute("INSERT OR IGNORE INTO instructional_question VALUES (?,?)",
                       (revision_id,target_question_id))
        db.execute("""
            INSERT INTO instructional_association_review
            (revision_id,old_question_id,pool_id,target_question_id,reviewer,notes)
            VALUES (?,?,?,?,?,?)
        """, (*key,target_question_id,reviewer.strip(),notes))
