"""Learn-o-Meter counts for a learner's subject scope, independent of study filters."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from itertools import groupby
from typing import Hashable, TypeVar

_Key = TypeVar("_Key", bound=Hashable)


@dataclass(frozen=True)
class QuestionProgress:
    """Current learner evidence. A miss is remembered even after recovery."""

    encounters: int
    ever_missed: bool
    mastered: bool
    credited: int = 0
    failures: int = 0

    def __post_init__(self) -> None:
        if self.encounters < 0 or (not self.encounters and (self.ever_missed or self.mastered)):
            raise ValueError("Inconsistent encounter history")


def adjusted_progress(events, mastered):
    """Replay (correct, earned mastery) in retained attempt order for display only.

    An incorrect answer opens one recovery period, even on first exposure.
    Only the recorded mastery transition can end it. Ordinary successes after
    mastery count immediately, independently of review deadlines.
    """
    encounters = credited = failures = 0
    recovering = established = False
    for correct, earned in events:
        encounters += 1
        if recovering:
            if correct and earned:
                credited += 1
                recovering = False
                established = True
        elif not correct:
            failures += 1
            recovering = True
        elif earned or established:
            credited += 1
            established = True
    return QuestionProgress(encounters, bool(failures), mastered and not recovering,
                            credited, failures)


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


def meter_band(evidence, mastery_requirement=1):
    if evidence is None or not evidence.encounters:
        return "unseen"
    if evidence.ever_missed:
        # Strictly above 75%, without floating-point rounding.
        return "green" if evidence.mastered and evidence.credited > 3 * evidence.failures else "red"
    if evidence.encounters <= mastery_requirement + 1:
        return "blue"
    return "green" if evidence.mastered else "red"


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
    counts = dict(red=0, green=0, blue=0, unseen=0)
    for key in set(scope):
        counts[meter_band(history.get(key), mastery_requirement)] += 1
    return MeterCounts(**counts)


def stored_meter(db, question_ids: Iterable[int], mastery_requirement: int) -> MeterCounts:
    ids = tuple(set(question_ids))
    return learn_o_meter(ids, stored_progress(db, ids), mastery_requirement)


def stored_progress(db, question_ids: Iterable[int]) -> dict[int, QuestionProgress]:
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
            f"""SELECT q.question_id, a.correct, e.status, m.status, a.confidence,
                       EXISTS (SELECT 1 FROM instructional_access i WHERE i.session_id=a.session_id
                               AND i.position=a.position AND i.phase='before')
                FROM exam_question AS q
                JOIN attempt AS a ON a.session_id=q.session_id AND a.position=q.position
                LEFT JOIN mastery_event AS e ON e.session_id=a.session_id AND e.position=a.position
                LEFT JOIN question_mastery AS m ON m.question_id=q.question_id
                WHERE q.question_id IN ({placeholders})
                ORDER BY q.question_id, a.rowid""",
            batch,
        )
        for qid, group in groupby(rows, key=lambda row: row[0]):
            events = []
            unseen = True
            for _, correct, event_status, status, confidence, assisted in group:
                # Conventional Learning can establish first mastery without
                # an adaptive event. It cannot close a recovery period.
                first = (unseen and event_status is None and confidence in ("C", "R")
                         and not assisted and correct)
                if confidence is not None or not correct:
                    unseen = False
                events.append((correct, first or event_status == "mastered"))
            history[qid] = adjusted_progress(events, status == "mastered")
    return history
