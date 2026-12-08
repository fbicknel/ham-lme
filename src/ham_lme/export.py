"""Portable diagnostic export from persisted examination snapshots."""
from contextlib import closing
from pathlib import Path
import json
import os
import tempfile
from .database import connect
from .session import _decode, _mastery_report
from .engine import Attempt, statistics
from .paths import database_path, data_dir

def export_session(path,sid,destination=None):
    with closing(connect(path)) as db:
        db.execute("BEGIN")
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
        for row in rows:
            item = json.loads(row["snapshot"])
            qid = item.pop("id")
            item["topics"] = [dict(t) for t in db.execute("SELECT t.name, qt.is_primary FROM question_topic qt JOIN topic t ON t.id=qt.topic_id WHERE qt.question_id=? ORDER BY qt.is_primary DESC,t.name",(qid,))]
            item["correct_displayed_choice"] = next(d for d,c in zip("ABCD",item["choices"]) if c[0]==item["correct_choice"])
            item["position"] = row["position"]+1
            item["synthetic"] = bool(row["synthetic"])
            item["choices"] = [{"displayed":d,"original":c[0],"wording":c[1]}
                               for d,c in zip("ABCD",item["choices"])]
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
                attempts.append(Attempt(_decode(row["snapshot"]),row["displayed_choice"],row["original_choice"],row["confidence"],bool(row["correct"])))
        data = {"version":1,"session":dict(session),"statistics":statistics(attempts),
                "questions":questions}
        report = _mastery_report(db,sid)
        if report is not None:
            data['mastery'] = report
    target = Path(destination) if destination else (data_dir() / "exports" if Path(path).resolve() == database_path().resolve() else Path("exports")) / f"{Path(path).stem}-session-{sid}.json"
    target = target.resolve()
    if target == Path(path).resolve():
        raise ValueError("Export cannot overwrite database")
    target.parent.mkdir(parents=True,exist_ok=True)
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
