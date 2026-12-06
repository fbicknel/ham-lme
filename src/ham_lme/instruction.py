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
