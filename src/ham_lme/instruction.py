"""Local instructional content; revisions and associations are append-only."""
from contextlib import closing
import json
from uuid import uuid4

from .database import connect


def save_revision(path, title, body, question_ids, *, provenance, license,
                  references=(), article_id=None, expected_revision=None):
    """Create an article or append a complete replacement revision atomically."""
    fields = (title, body, provenance, license)
    if any(not isinstance(v, str) or not v.strip() for v in fields):
        raise ValueError("Title, body, provenance and license are required")
    ids = tuple(question_ids)
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("Supply distinct question revision IDs")
    refs = tuple(references)
    if any(not isinstance(v, str) or not v.strip() for v in refs):
        raise ValueError("References must be nonempty strings")
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if article_id is None:
            if expected_revision is not None:
                raise ValueError("New article cannot have an expected revision")
            article_id = str(uuid4())
            db.execute("INSERT INTO instructional_article(id) VALUES (?)", (article_id,))
            revision = 1
        else:
            previous = db.execute(
                "SELECT MAX(revision) FROM instructional_revision WHERE article_id=?",
                (article_id,)).fetchone()[0]
            if previous is None or expected_revision != previous:
                raise ValueError("Unknown article or stale revision")
            revision = previous + 1
        rid = db.execute(
            """INSERT INTO instructional_revision
               (article_id, revision, title, body, provenance, license, references_json)
               VALUES (?,?,?,?,?,?,?)""",
            (article_id, revision, title.strip(), body, provenance, license,
             json.dumps(refs))).lastrowid
        db.executemany("INSERT INTO instructional_question VALUES (?,?)",
                       ((rid, qid) for qid in ids))
        return article_id, revision


def article_revision(path, article_id, revision=None):
    """Read an exact revision, or the latest revision if omitted."""
    with closing(connect(path)) as db:
        db.execute("BEGIN")
        row = db.execute(
            """SELECT * FROM instructional_revision
               WHERE article_id=? AND (? IS NULL OR revision=?)
               ORDER BY revision DESC LIMIT 1""",
            (article_id, revision, revision)).fetchone()
        if row is None:
            raise ValueError("Unknown instructional revision")
        result = dict(row)
        result["references"] = json.loads(result.pop("references_json"))
        result["question_ids"] = [r[0] for r in db.execute(
            "SELECT question_id FROM instructional_question WHERE revision_id=? ORDER BY question_id",
            (row["id"],))]
        return result


def articles_for_question(path, question_id):
    """List latest associated revisions, including unreviewed drafts."""
    with closing(connect(path)) as db:
        return [dict(row) for row in db.execute(
            """SELECT r.article_id, r.revision, r.title
               FROM instructional_revision r
               JOIN instructional_question q ON q.revision_id=r.id
               WHERE q.question_id=? AND r.revision=(
                   SELECT MAX(revision) FROM instructional_revision
                   WHERE article_id=r.article_id)
               ORDER BY r.title, r.article_id""", (question_id,))]


REVIEW_STATUSES = frozenset(("draft", "validated", "reviewed", "approved",
                             "disputed", "superseded"))


def record_review(path, article_id, revision, status, reviewer, notes):
    """Append a local review decision against one exact article revision."""
    if status not in REVIEW_STATUSES:
        raise ValueError("Unknown review status")
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError("Reviewer identity is required")
    if not isinstance(notes, str) or not notes.strip():
        raise ValueError("Review notes are required")
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT id FROM instructional_revision WHERE article_id=? AND revision=?",
            (article_id, revision)).fetchone()
        if row is None:
            raise ValueError("Unknown instructional revision")
        return db.execute(
            """INSERT INTO instructional_review(revision_id,status,reviewer,notes)
               VALUES (?,?,?,?)""",
            (row["id"], status, reviewer.strip(), notes)).lastrowid


def review_history(path, article_id, revision):
    with closing(connect(path)) as db:
        return [dict(row) for row in db.execute(
            """SELECT v.* FROM instructional_review v
               JOIN instructional_revision r ON r.id=v.revision_id
               WHERE r.article_id=? AND r.revision=? ORDER BY v.id""",
            (article_id, revision))]


def list_articles(path):
    """Latest revisions with local review status; absence of review means draft."""
    with closing(connect(path)) as db:
        return [dict(row) for row in db.execute(
            """SELECT r.article_id,r.revision,r.title,
               COALESCE((SELECT v.status FROM instructional_review v
                         WHERE v.revision_id=r.id ORDER BY v.id DESC LIMIT 1),
                        'draft') AS status
               FROM instructional_revision r
               WHERE r.revision=(SELECT MAX(revision) FROM instructional_revision
                                 WHERE article_id=r.article_id)
               ORDER BY r.title,r.article_id""")]


def access_instruction(path, sid, position, *, after=False):
    """Return associated lessons and persist access before displaying them."""
    from .exam_category import require_learning
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        require_learning(db,sid)
        row = db.execute("""SELECT q.question_id, a.position AS answered
            FROM exam_question q LEFT JOIN attempt a
            ON a.session_id=q.session_id AND a.position=q.position
            WHERE q.session_id=? AND q.position=?""", (sid, position)).fetchone()
        if row is None or (row["answered"] is not None) != after:
            raise ValueError("Instruction access does not match presentation phase")
        lessons = [dict(r) for r in db.execute("""
            SELECT r.id,r.title,r.body FROM instructional_revision r
            JOIN instructional_question q ON q.revision_id=r.id
            WHERE q.question_id=? AND r.revision=(
                SELECT MAX(revision) FROM instructional_revision WHERE article_id=r.article_id)
            ORDER BY r.title,r.id""", (row["question_id"],))]
        for lesson in lessons:
            db.execute("""INSERT OR IGNORE INTO instructional_access
                (session_id,position,revision_id,phase) VALUES (?,?,?,?)""",
                (sid,position,lesson["id"],"after" if after else "before"))
        return lessons
