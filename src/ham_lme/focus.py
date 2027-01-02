"""Qualification-level Focus choices and the current saved Learning session."""
from contextlib import closing
from dataclasses import dataclass
import json

from .database import connect
from .engine import unattempted_ids
from .retention_selection import focused_ids
from .selector import Item


MODES = {"recommended": "Recommended", "new": "New", "weak": "Weak",
         "due": "Due", "all": "All"}


def choices(db, ids, at, policy):
    ids = tuple(dict.fromkeys(ids))
    new = len(unattempted_ids(db, ids))
    weak = len(focused_ids(db, ids, at, policy, weak=True))
    due = len(focused_ids(db, ids, at, policy, due=True))
    return [
        Item("recommended", MODES["recommended"], "Mix new questions, recovery and reviews"),
        Item("new", MODES["new"], str(new) if new else "You have answered every question here", bool(new)),
        Item("weak", MODES["weak"], str(weak) if weak else "No weak questions", bool(weak)),
        Item("due", MODES["due"], str(due) if due else "No reviews due", bool(due)),
        Item("all", MODES["all"], str(len(ids))),
    ]


@dataclass(frozen=True)
class SavedFocus:
    sid: int
    mode: str
    codes: tuple[str, ...]
    resumable: bool

    @property
    def label(self):
        return f"{MODES[self.mode]} | {', '.join(self.codes)}"


def latest(path, context):
    """Only the newest Focus in the active program can be continued by L.

    Check completion and archive status after choosing the record, so ending
    a segment cannot silently bring an older session back into Learn.
    """
    with closing(connect(path)) as db:
        rows = db.execute("""SELECT s.id, s.completed_at, s.archived_at, s.selection_telemetry
            FROM exam_session s JOIN exam_scope e ON e.session_id=s.id
            JOIN adaptive_exam a ON a.session_id=s.id
            WHERE e.program_code=? AND instr(s.selection_telemetry, '"learning_focus"') > 0
            ORDER BY s.id DESC""", (context.program_code,))
        for sid, completed, archived, raw in rows:
            data = json.loads(raw)
            if not isinstance(data, dict) or "learning_focus" not in data:
                continue
            mode = data["learning_focus"]
            codes = data.get("qualifications")
            if (not isinstance(mode, str) or mode not in MODES or
                    not isinstance(codes, list) or not codes or
                    any(not isinstance(c, str) or not c.isprintable() for c in codes)):
                raise ValueError("Invalid saved Learning focus")
            return SavedFocus(sid, mode, tuple(codes), completed is None and archived is None)
    return None
