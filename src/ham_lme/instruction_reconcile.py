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
    if not links:
        return
    matches = defaultdict(list)
    by_id = {}
    for q in db.execute("SELECT id,official_id FROM question WHERE pool_id=? AND withdrawn=0", (pool_id,)):
        matches[fingerprint(db,q["id"])].append(q["id"])
        by_id[q["official_id"]] = q["id"]
    withdrawn = {r[0] for r in db.execute(
        "SELECT official_id FROM withdrawn_question WHERE pool_id=?", (pool_id,))}
    for revision, old, official in links:
        candidates = matches[fingerprint(db,old)]
        target = None
        if official in withdrawn:
            status = "withdrawn"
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
