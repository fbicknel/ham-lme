"""Portable diagnostic export from persisted examination snapshots."""
from contextlib import closing
from pathlib import Path
import json
import os
import tempfile
import yaml
from .database import connect
from .session import session_statistics

def export_session(path,sid,destination=None):
    with closing(connect(path)) as db:
        db.execute("BEGIN")
        session = db.execute("SELECT * FROM exam_session WHERE id=?",(sid,)).fetchone()
        if session is None:
            raise ValueError("Unknown session")
        rows = db.execute("""SELECT q.position,q.snapshot,p.synthetic,a.displayed_choice,
            a.original_choice,a.confidence,a.correct,a.elapsed_seconds,a.answered_at
            FROM exam_question q JOIN question original ON original.id=q.question_id
            JOIN pool p ON p.id=original.pool_id
            LEFT JOIN attempt a ON a.session_id=q.session_id AND a.position=q.position
            WHERE q.session_id=? ORDER BY q.position""",(sid,)).fetchall()
        questions = []
        for row in rows:
            item = json.loads(row["snapshot"])
            item.pop("id")
            item["position"] = row["position"]+1
            item["synthetic"] = bool(row["synthetic"])
            item["choices"] = [{"displayed":d,"original":c[0],"wording":c[1]}
                               for d,c in zip("ABCD",item["choices"])]
            item["attempt"] = None if row["answered_at"] is None else {
                k: bool(row[k]) if k=="correct" else row[k]
                for k in ("displayed_choice","original_choice","confidence","correct","elapsed_seconds","answered_at")}
            questions.append(item)
        data = {"version":1,"session":dict(session),"statistics":session_statistics(path,sid),
                "questions":questions}
    target = Path(destination) if destination else Path("exports")/f"{Path(path).stem}-session-{sid}.yaml"
    target = target.resolve()
    if target == Path(path).resolve():
        raise ValueError("Export cannot overwrite database")
    target.parent.mkdir(parents=True,exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=target.parent,delete=False) as stream:
            temp = Path(stream.name)
            yaml.safe_dump(data,stream,sort_keys=False,allow_unicode=True)
        os.replace(temp,target)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
    return target
