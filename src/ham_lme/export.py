"""Portable diagnostic export from persisted examination snapshots."""
from contextlib import closing
from pathlib import Path
import json
import os
import stat
import tempfile
from .database import connect
from .session import _decode, _decode_attempt, _mastery_report
from .session_scope import _stored
from .engine import statistics
from .paths import database_path, data_dir

def _export_target(path, sid, destination):
    """Trust local parent directories, but never follow the output leaf."""
    database = Path(path).resolve()
    if destination is None:
        folder = data_dir() / "exports" if database == database_path().resolve() else Path("exports")
        target = folder / f"{Path(path).stem}-session-{sid}.json"
    else:
        target = Path(destination)
    target = target.parent.resolve() / target.name
    if target == database or target in {
        database.with_name(database.name + suffix) for suffix in ("-wal", "-shm", "-journal")
    }:
        raise ValueError("Export cannot overwrite database or SQLite sidecar")
    try:
        info = target.lstat()
    except FileNotFoundError:
        return target
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("Export requires a regular file, not a link or special file")
    if os.path.samestat(info, database.stat()):
        raise ValueError("Export cannot overwrite database")
    return target


def export_session(path,sid,destination=None):
    with closing(connect(path)) as db:
        db.execute("BEGIN")
        from .exam_category import require_learning
        require_learning(db,sid)
        session = db.execute("SELECT * FROM exam_session WHERE id=?",(sid,)).fetchone()
        if session is None:
            raise ValueError("Unknown session")
        rows = db.execute("""SELECT q.position,q.snapshot,p.synthetic,a.displayed_choice,
            a.original_choice,a.confidence,a.correct,a.elapsed_seconds,a.timing_quality,a.answered_at,
            m.prior_status,m.prior_level,m.status AS mastery_status,m.level AS mastery_level,
            m.failed_cycles,m.due, x.position AS mixer_position, x.decision AS mixer_decision
            FROM exam_question q JOIN question original ON original.id=q.question_id
            JOIN pool p ON p.id=original.pool_id
            LEFT JOIN attempt a ON a.session_id=q.session_id AND a.position=q.position
            LEFT JOIN mastery_event m ON m.session_id=q.session_id AND m.position=q.position
            LEFT JOIN adaptive_mixer x ON x.session_id=q.session_id AND x.position=q.position
            WHERE q.session_id=? ORDER BY q.position""",(sid,)).fetchall()
        questions = []
        attempts = []
        typed_session = False
        for row in rows:
            item = json.loads(row["snapshot"])
            qid = item.pop("id")
            item["topics"] = [dict(t) for t in db.execute("SELECT t.name, qt.is_primary FROM question_topic qt JOIN topic t ON t.id=qt.topic_id WHERE qt.question_id=? ORDER BY qt.is_primary DESC,t.name",(qid,))]
            typed = "key" in item
            typed_session |= typed
            if typed:
                item["correct_displayed_positions"] = [i for i,c in enumerate(item["choices"],1) if c[0] in item["key"]["correct_ids"]]
            else:
                item["correct_displayed_choice"] = next(d for d,c in zip("ABCD",item["choices"]) if c[0]==item["correct_choice"])
            item["position"] = row["position"]+1
            item["synthetic"] = bool(row["synthetic"])
            item["choices"] = [{"displayed":d,"original":c[0],"wording":c[1]}
                               for d,c in zip(range(1,len(item["choices"])+1) if typed else "ABCD",item["choices"])]
            item["attempt"] = None if row["answered_at"] is None else {
                k: bool(row[k]) if k=="correct" else row[k]
                for k in ("displayed_choice","original_choice","confidence","correct","elapsed_seconds","answered_at","timing_quality")}
            item["mastery_transition"] = None if row["mastery_status"] is None else {
                "prior_status": row["prior_status"], "prior_level": row["prior_level"],
                "status": row["mastery_status"], "level": row["mastery_level"],
                "failed_cycles": row["failed_cycles"], "due_position": row["due"],
                "intervening_questions": None if row["due"] is None else row["due"] - row["position"] - 2}
            if row["mixer_position"] is not None:
                item["supplementary"] = True
                item["mixer_decision"] = row["mixer_decision"]
            questions.append(item)
            if item["attempt"] is not None:
                attempt = _decode_attempt(db,row,sid)
                attempts.append(attempt)
                if typed:
                    item["attempt"].pop("displayed_choice")
                    item["attempt"].pop("original_choice")
                    item["attempt"]["displayed_positions"] = list(attempt.displayed_positions)
                    item["attempt"]["original_ids"] = list(attempt.original_ids)
        scope = _stored(db,sid)
        data = {"version":2 if typed_session else 1,"session":dict(session),
                "statistics":statistics(attempts,memberships=scope["memberships"] if scope else None),
                "questions":questions}
        if scope is not None:
            data["scope"] = scope
        report = _mastery_report(db,sid)
        if report is not None:
            data['mastery'] = report
    target = _export_target(path, sid, destination)
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=target.parent,delete=False) as stream:
            temp = Path(stream.name)
            json.dump(data,stream,indent=2,ensure_ascii=False,allow_nan=False)
            stream.write("\n")
        os.replace(temp,target)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
    return target
