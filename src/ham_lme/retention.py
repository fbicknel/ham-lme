"""Read-only evidence for future retention policies."""
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class Evidence:
    session_id: int
    position: int
    answered_at: datetime
    correct: bool
    confidence: str
    elapsed_seconds: float
    timing_quality: str
    mastery_status: str | None
    mastery_level: int | None

    @property
    def qualifies(self):
        return self.correct and self.confidence in ("C", "R")


def history(db, question_id):
    """Retained attempts for one exact question revision, in insertion order.

    Conventional attempts have no adaptive transition. Do not infer mastery
    from qualification alone. Callers own the read transaction.
    """
    rows = db.execute("""SELECT a.session_id,a.position,a.answered_at,
        a.correct,a.confidence,a.elapsed_seconds,a.timing_quality,
        m.status,m.level
        FROM attempt a JOIN exam_question q
          ON q.session_id=a.session_id AND q.position=a.position
        LEFT JOIN mastery_event m
          ON m.session_id=a.session_id AND m.position=a.position
        WHERE q.question_id=? ORDER BY a.rowid""", (question_id,))
    result = []
    for row in rows:
        timestamp = datetime.fromisoformat(row["answered_at"])
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        result.append(Evidence(row["session_id"], row["position"],
            timestamp.astimezone(timezone.utc), bool(row["correct"]),
            row["confidence"], row["elapsed_seconds"], row["timing_quality"],
            row["status"], row["level"]))
    return tuple(result)
