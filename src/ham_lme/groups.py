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
    from .exam_category import require_learning
    require_learning(db,sid)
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


def generate_group(path, name, maximum, classes=("T","G","E"), *,
                   coverage="full", adaptive=True, synthetic=False, seed=None,
                   mastery_policy=None):
    """Allocate a shuffled target exactly once, committing all members together."""
    from .engine import select_questions, allocated_ids
    from .session import _create_session
    if type(maximum) is not int or maximum < 1:
        raise ValueError("Maximum questions must be positive")
    if coverage not in ("full", "unallocated"):
        raise ValueError("Invalid group coverage mode")
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        population = select_questions(path, None, classes, synthetic=synthetic, seed=seed)
        if coverage == "unallocated":
            excluded = allocated_ids(db)
            population = [q for q in population if q.id not in excluded]
        if not population:
            raise ValueError("No questions remain for group generation")
        gid = _create_group(db, name, [q.id for q in population])
        label = _require(db, gid)["name"]
        count = (len(population) + maximum - 1) // maximum
        width = len(str(count))
        for index, offset in enumerate(range(0, len(population), maximum), 1):
            chunk = population[offset:offset+maximum]
            sid = _create_session(db, chunk, adaptive=adaptive,
                                  mastery_policy=mastery_policy if adaptive else None,
                                  wider=population if adaptive else (),
                                  name=f"{label} [{index:0{width}d}/{count}]",
                                  presentation_options={"instant": True})
            _add_member(db, gid, sid)
        return gid


def group_progress(path, gid):
    """Summarize retained members and frozen target revisions."""
    with closing(connect(path)) as db:
        db.execute("BEGIN")
        group = _require(db, gid)
        counts = db.execute("""
            SELECT count(*) AS members, count(s.completed_at) AS completed,
                   count(s.archived_at) AS archived
            FROM exam_group_member m JOIN exam_session s ON s.id=m.session_id
            WHERE m.group_id=?
        """, (gid,)).fetchone()
        coverage = db.execute("""
            WITH members AS (
                SELECT session_id FROM exam_group_member WHERE group_id=:gid
            ), allocated AS (
                SELECT c.question_id FROM adaptive_candidate c JOIN members m
                    ON m.session_id=c.session_id WHERE c.initial=1
                UNION
                SELECT e.question_id FROM exam_question e JOIN members m
                    ON m.session_id=e.session_id WHERE NOT EXISTS (
                        SELECT 1 FROM adaptive_exam a WHERE a.session_id=e.session_id)
            ), practiced AS (
                SELECT DISTINCT e.question_id FROM exam_question e JOIN members m
                    ON m.session_id=e.session_id JOIN attempt a
                    ON a.session_id=e.session_id AND a.position=e.position
            )
            SELECT count(*) AS target, count(al.question_id) AS allocated,
                count(pr.question_id) AS practiced,
                count(CASE WHEN qm.status='mastered' THEN 1 END) AS globally_mastered
            FROM exam_group_target t
            LEFT JOIN allocated al ON al.question_id=t.question_id
            LEFT JOIN practiced pr ON pr.question_id=t.question_id
            LEFT JOIN question_mastery qm ON qm.question_id=t.question_id
            WHERE t.group_id=:gid
        """, {"gid": gid}).fetchone()
        attempts = db.execute("""
            SELECT count(*) AS attempts, coalesce(sum(a.correct),0) AS correct
            FROM attempt a JOIN exam_group_member m ON m.session_id=a.session_id
            WHERE m.group_id=?
        """, (gid,)).fetchone()
        result = dict(counts) | dict(coverage) | dict(attempts)
        return dict(id=gid, name=group["name"], **result,
                    accuracy=result["correct"]/result["attempts"] if result["attempts"] else None)


def verify_group(path, gid):
    """Compare initial allocations, not incidental presentations, to the frozen target."""
    with closing(connect(path)) as db:
        db.execute("BEGIN")
        return _verify_group(db, gid)


def _verify_group(db, gid):
        _require(db, gid)
        target = {r[0] for r in db.execute(
            "SELECT question_id FROM exam_group_target WHERE group_id=?", (gid,))}
        allocations = {}
        for row in db.execute("""
            WITH members AS (
                SELECT session_id FROM exam_group_member WHERE group_id=?
            )
            SELECT c.question_id, c.session_id FROM adaptive_candidate c
                JOIN members m ON m.session_id=c.session_id WHERE c.initial=1
            UNION ALL
            SELECT DISTINCT e.question_id, e.session_id FROM exam_question e
                JOIN members m ON m.session_id=e.session_id WHERE NOT EXISTS (
                    SELECT 1 FROM adaptive_exam a WHERE a.session_id=e.session_id)
        """, (gid,)):
            allocations.setdefault(row[0], []).append(row[1])
        missing = sorted(target - allocations.keys())
        unexpected = sorted(allocations.keys() - target)
        duplicates = {qid: sorted(sids) for qid, sids in sorted(allocations.items())
                      if len(sids) > 1}
        return dict(target=len(target), allocated=len(target & allocations.keys()),
                    missing=missing, unexpected=unexpected, duplicates=duplicates,
                    valid=not (missing or unexpected or duplicates))


def repair_group(path, gid, maximum, *, adaptive=True, mastery_policy=None):
    """Append missing initial allocations atomically; never alter retained members."""
    from .engine import Question
    from .session import _create_session
    if type(maximum) is not int or maximum < 1:
        raise ValueError("Maximum questions must be positive")
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        group = _require(db, gid)
        if group["archived_at"]:
            raise ValueError("Restore the group before repairing it")
        report = _verify_group(db, gid)
        if report["duplicates"] or report["unexpected"]:
            raise ValueError("Resolve duplicate or unexpected allocations before gap repair")
        questions = []
        for qid in report["missing"]:
            row = db.execute("""SELECT q.*,p.license_class,p.revision FROM question q
                JOIN pool p ON p.id=q.pool_id WHERE q.id=? AND q.withdrawn=0""",
                (qid,)).fetchone()
            if row is None:
                raise ValueError(f"Unavailable target revision {qid}")
            choices = tuple(tuple(c) for c in db.execute(
                "SELECT letter,wording FROM choice WHERE question_id=? ORDER BY letter", (qid,)))
            if len(choices) != 4:
                raise ValueError(f"Invalid choices for target revision {qid}")
            questions.append(Question(qid,row["official_id"],row["license_class"],
                row["revision"],row["wording"],choices,row["correct_choice"],row["figure"]))
        created = []
        for offset in range(0,len(questions),maximum):
            ordinal = db.execute("SELECT coalesce(max(ordinal)+1,0) FROM exam_group_member WHERE group_id=?",
                                 (gid,)).fetchone()[0]
            sid = _create_session(db, questions[offset:offset+maximum],
                adaptive=adaptive, mastery_policy=mastery_policy if adaptive else None,
                wider=questions if adaptive else (),
                name=f"{group['name']} [repair {ordinal+1}]",
                presentation_options={"instant": True})
            _add_member(db,gid,sid)
            created.append(sid)
        return created
