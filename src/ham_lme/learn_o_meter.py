"""Learn-o-Meter counts for a learner's subject scope, independent of study filters."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Hashable, TypeVar

_Key = TypeVar("_Key", bound=Hashable)


@dataclass(frozen=True)
class QuestionProgress:
    """Current learner evidence. A miss is remembered even after recovery."""

    encounters: int
    ever_missed: bool
    mastered: bool

    def __post_init__(self) -> None:
        if self.encounters < 0 or (not self.encounters and (self.ever_missed or self.mastered)):
            raise ValueError("Inconsistent encounter history")


@dataclass(frozen=True)
class MeterCounts:
    """Exact counts in bottom-to-top display order."""

    red: int
    green: int
    blue: int
    unseen: int

    @property
    def total(self) -> int:
        return self.red + self.green + self.blue + self.unseen


def learn_o_meter(
    scope: Iterable[_Key],
    history: Mapping[_Key, QuestionProgress],
    mastery_requirement: int,
) -> MeterCounts:
    """Count each question once. Missing evidence means unseen.

    Pass the full subject scope before applying New, Weak or other study filters.
    The existing mastery engine decides recovery, independently of encounter count.
    """
    if mastery_requirement < 1:
        raise ValueError("Mastery requirement must be positive")
    red = green = blue = unseen = 0
    for key in set(scope):
        evidence = history.get(key)
        if evidence is None or not evidence.encounters:
            unseen += 1
        elif evidence.ever_missed:
            if evidence.mastered:
                green += 1
            else:
                red += 1
        elif evidence.encounters <= mastery_requirement + 1:
            blue += 1
        elif evidence.mastered:
            green += 1
        else:
            # Confidence can prevent mastery even after many correct answers.
            red += 1
    return MeterCounts(red, green, blue, unseen)


def stored_meter(db, question_ids: Iterable[int], mastery_requirement: int) -> MeterCounts:
    """Read submitted encounters and current mastery for a resolved subject scope.

    Both legacy and typed responses use the same attempt ledger. Practice counts
    as exposure but cannot grant mastery. Call inside a read transaction when
    the scope and evidence need to share a snapshot.
    """
    ids = tuple(set(question_ids))
    history = {}
    for start in range(0, len(ids), 500):
        batch = ids[start:start + 500]
        placeholders = ",".join("?" for _ in batch)
        rows = db.execute(
            f"""SELECT q.question_id, COUNT(*), MIN(a.correct), m.status
                FROM exam_question AS q
                JOIN attempt AS a ON a.session_id=q.session_id AND a.position=q.position
                LEFT JOIN question_mastery AS m ON m.question_id=q.question_id
                WHERE q.question_id IN ({placeholders})
                GROUP BY q.question_id, m.status""",
            batch,
        )
        for qid, count, all_correct, status in rows:
            history[qid] = QuestionProgress(count, not all_correct, status == "mastered")
    return learn_o_meter(ids, history, mastery_requirement)
