"""Persistent single-level examination groups and frozen revision targets."""
from contextlib import closing
from .database import connect
from .session import _name


def _require(db, gid):
    row = db.execute("SELECT * FROM exam_group WHERE id=?", (gid,)).fetchone()
    if row is None:
        raise ValueError("Unknown examination group")
    return row


def _create_group(db, name, target_ids):
    label, key = _name(name)
    if label is None:
        raise ValueError("Group name is required")
    ids = tuple(target_ids)
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("Group target must contain distinct question revisions")
    gid = db.execute("INSERT INTO exam_group(name,name_key) VALUES (?,?)",
                     (label,key)).lastrowid
    db.executemany("INSERT INTO exam_group_target VALUES (?,?)",
                   [(gid,qid) for qid in ids])
    return gid


def create_group(path, name, target_ids):
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        return _create_group(db, name, target_ids)


def _add_member(db, gid, sid):
    _require(db, gid)
    ordinal = db.execute("SELECT coalesce(max(ordinal)+1,0) FROM exam_group_member WHERE group_id=?",
                         (gid,)).fetchone()[0]
    db.execute("INSERT INTO exam_group_member(group_id,session_id,ordinal) VALUES (?,?,?)",
               (gid,sid,ordinal))


def add_member(path, gid, sid):
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        _add_member(db, gid, sid)


def group_details(path, gid):
    with closing(connect(path)) as db:
        db.execute("BEGIN")
        result = dict(_require(db, gid))
        result["target_ids"] = [r[0] for r in db.execute(
            "SELECT question_id FROM exam_group_target WHERE group_id=? ORDER BY question_id", (gid,))]
        result["session_ids"] = [r[0] for r in db.execute(
            "SELECT session_id FROM exam_group_member WHERE group_id=? ORDER BY ordinal", (gid,))]
        return result


def list_groups(path, *, include_archived=False):
    with closing(connect(path)) as db:
        return [dict(r) for r in db.execute(
            "SELECT * FROM exam_group " +
            ("" if include_archived else "WHERE archived_at IS NULL ") + "ORDER BY id")]


def rename_group(path, gid, name):
    label, key = _name(name)
    if label is None:
        raise ValueError("Group name is required")
    with closing(connect(path)) as db, db:
        _require(db, gid)
        db.execute("UPDATE exam_group SET name=?,name_key=? WHERE id=?", (label,key,gid))


def archive_group(path, gid, archived=True):
    with closing(connect(path)) as db, db:
        _require(db, gid)
        db.execute("UPDATE exam_group SET archived_at=" +
                   ("CURRENT_TIMESTAMP" if archived else "NULL") + " WHERE id=?", (gid,))


def fold_group(path, gid, folded=True):
    with closing(connect(path)) as db, db:
        _require(db, gid)
        db.execute("UPDATE exam_group SET folded=? WHERE id=?", (int(bool(folded)),gid))
