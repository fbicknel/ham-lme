"""UI-independent survey selection and LME scoring."""
from dataclasses import dataclass
from contextlib import closing
from datetime import date, datetime, timezone
from .retention_selection import due_reviews, focused_ids, NoEligibleQuestions, selection_weights, weighted_sample
from .retention_policy import RetentionPolicy
import random
import re
from .database import connect

@dataclass(frozen=True)
class Question:
    id: int
    official_id: str
    license_class: str
    revision: str
    wording: str
    choices: tuple[tuple[str, str], ...]
    correct_choice: str
    figure: str | None

@dataclass(frozen=True)
class Attempt:
    question: Question
    displayed_choice: str
    original_choice: str
    confidence: str
    correct: bool

def select_questions(path, count, classes, *, synthetic=False, as_of=None,
                     seed=None, shuffle_questions=True, shuffle_answers=True,
                     include=(), quotas=None, outstanding_percent=0, retention_at=None, retention_policy=RetentionPolicy(), weak=False, due=False):
    """Select without replacement from the latest effective revision per class."""
    classes = tuple(dict.fromkeys(classes))
    if not classes or any(c not in ("T", "G", "E") for c in classes):
        raise ValueError("Select valid license classes")
    if count is not None and (type(count) is not int or count < 1):
        raise ValueError("Question count must be positive")
    if type(outstanding_percent) is not int or not 0 <= outstanding_percent <= 100:
        raise ValueError("outstanding_percent must be an integer from 0 to 100")
    day = as_of or date.today().isoformat()
    rng = random.Random(seed)
    answer_rng = random.Random(rng.getrandbits(128))
    marks = ",".join("?" for _ in classes)
    with closing(connect(path)) as db:
        rows = db.execute(f"""
            WITH eligible AS (
                SELECT *, row_number() OVER (
                    PARTITION BY license_class ORDER BY effective_from DESC, id DESC
                ) AS rank
                FROM pool WHERE synthetic=? AND effective_from<=? AND effective_to>=?
                    AND license_class IN ({marks})
            )
            SELECT q.*, p.license_class, p.revision
            FROM question q JOIN eligible p ON p.id=q.pool_id
            WHERE p.rank=1 AND q.withdrawn=0 ORDER BY q.id
        """, (int(synthetic), day, day, *classes)).fetchall()
        if weak or due:
            if include or quotas is not None:
                raise ValueError('Focused selection cannot use required IDs or quotas')
            ranked = focused_ids(db, (r['id'] for r in rows),
                retention_at or datetime.now(timezone.utc), retention_policy, weak=weak, due=due)
            if not ranked:
                raise NoEligibleQuestions('No eligible weak or due questions')
            by_revision = {r['id']: r for r in rows}
            rows = [by_revision[qid] for qid in ranked]
            count = min(count, len(rows)) if count is not None else len(rows)
            outstanding_percent = 0
        if count is None:
            count = len(rows)
        if count > len(rows):
            raise ValueError(f"Requested {count} questions; only {len(rows)} available")
        include = tuple(include)
        by_id = {r["official_id"]: r for r in rows}
        if len(set(include)) != len(include) or len(include) > count:
            raise ValueError("Invalid required question count or duplicate IDs")
        missing = set(include) - by_id.keys()
        if missing:
            raise ValueError("Unavailable required questions: " + ", ".join(sorted(missing)))
        selected = [by_id[i] for i in include]
        remaining = [r for r in rows if r["official_id"] not in include]
        weights = selection_weights(db, (r['id'] for r in rows), retention_at or datetime.now(timezone.utc), retention_policy) if (weak or due or retention_at is not None) else None
        def sample(items, n):
            return weighted_sample(items, n, weights, rng, key=lambda r: r['id']) if weights is not None else rng.sample(items, n)
        if outstanding_percent:
            # Latest retained evidence distinguishes deferred from reinforcing.
            history = {r["question_id"]: r for r in db.execute("""
                SELECT question_id, status, last_attempt, event_status FROM (
                    SELECT q.question_id, m.status, a.answered_at AS last_attempt,
                        e.status AS event_status,
                        row_number() OVER (PARTITION BY q.question_id ORDER BY a.rowid DESC) AS rank
                    FROM question_mastery m JOIN exam_question q ON q.question_id=m.question_id
                    JOIN attempt a ON a.session_id=q.session_id AND a.position=q.position
                    LEFT JOIN mastery_event e ON e.session_id=a.session_id AND e.position=a.position
                    WHERE m.status='reinforcing'
                ) WHERE rank=1
            """)}
            due = due_reviews(db, (r["id"] for r in rows if r["id"] not in history),
                              retention_at, retention_policy) if retention_at is not None else {}
            outstanding = history.keys() | due.keys()
            target = (count * outstanding_percent + 50) // 100
            needed = max(0, target - sum(r["id"] in outstanding for r in selected))
            candidates = [r for r in remaining if r["id"] in outstanding]
            rng.shuffle(candidates)
            candidates.sort(key=lambda r: (
                (0 if history[r["id"]]["event_status"] == "deferred" else 1,
                 history[r["id"]]["last_attempt"]) if r["id"] in history
                else (2, due[r["id"]].isoformat())))
            for r in candidates:
                if needed == 0 or len(selected) == count:
                    break
                cls = r["license_class"]
                if quotas is not None and sum(x["license_class"] == cls for x in selected) >= quotas.get(cls, 0):
                    continue
                selected.append(r)
                remaining.remove(r)
                needed -= 1
        if quotas is None:
            selected += sample(remaining, count-len(selected))
        else:
            if set(quotas) != set(classes) or any(type(n) is not int or n < 0 for n in quotas.values()) or sum(quotas.values()) != count:
                raise ValueError("Invalid class quotas")
            for cls in classes:
                needed = quotas[cls] - sum(r["license_class"] == cls for r in selected)
                candidates = [r for r in remaining if r["license_class"] == cls]
                if needed < 0 or needed > len(candidates):
                    raise ValueError(f"Cannot satisfy quota for {cls}")
                selected += sample(candidates, needed)
        if shuffle_questions and (include or quotas is not None or outstanding_percent):
            rng.shuffle(selected)
        if not shuffle_questions:
            selected.sort(key=lambda row: row["id"])
        questions = []
        for row in selected:
            choices = [tuple(c) for c in db.execute(
                "SELECT letter,wording FROM choice WHERE question_id=? ORDER BY letter",
                (row["id"],))]
            if len(choices) != 4:
                raise ValueError(f"Question {row['official_id']} lacks four choices")
            if shuffle_answers and row["shuffle_safe"]:
                answer_rng.shuffle(choices)
            questions.append(Question(row["id"], row["official_id"],
                row["license_class"], row["revision"], row["wording"],
                tuple(choices), row["correct_choice"], row["figure"]))
    return questions

def parse_answer(value):
    match = re.fullmatch(r"([A-D])-?([CREG])", value.strip().upper())
    if not match:
        raise ValueError("Enter A-D followed by C, R, E or G")
    return match.groups()

def evaluate(question, value):
    displayed, confidence = parse_answer(value)
    original = question.choices[ord(displayed)-ord("A")][0]
    return Attempt(question, displayed, original, confidence,
                   original == question.correct_choice)

def statistics(attempts):
    attempts = list(attempts)
    def summarize(items):
        total = len(items)
        correct = sum(a.correct for a in items)
        mastered = sum(a.correct and a.confidence in ("C", "R") for a in items)
        return {
            "total": total, "correct": correct, "mastered": mastered,
            "score": correct / total if total else None,
            "mastery": mastered / total if total else None,
            "confidence": {c: {
                "correct": sum(a.correct and a.confidence == c for a in items),
                "incorrect": sum(not a.correct and a.confidence == c for a in items)
            } for c in "CREG"}
        }
    return {"overall": summarize(attempts),
            "classes": {c: summarize([a for a in attempts
                        if a.question.license_class == c]) for c in "TGE"}}
