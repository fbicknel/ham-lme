"""UI-independent survey selection and LME scoring."""
from dataclasses import dataclass
from contextlib import closing
from datetime import date, datetime, timezone
from .retention_selection import focused_ids, NoEligibleQuestions, selection_weights, weighted_sample
from .retention_policy import RetentionPolicy
import random
import re
from .database import connect
from .answer_formats import ChoiceKey, ChoiceResponse, SINGLE_CHOICE, evaluate_learning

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

class SelectedQuestions(list):
    """List-compatible population carrying its selection snapshot."""
    def __init__(self, questions, telemetry):
        super().__init__(questions)
        self.telemetry = telemetry


def unattempted_ids(db, ids):
    """Exact revisions without a submitted answer, including allocated ones."""
    attempted = db.execute("""SELECT DISTINCT q.question_id FROM exam_question q
        JOIN attempt a ON a.session_id=q.session_id AND a.position=q.position""")
    return set(ids).difference(row[0] for row in attempted)


def allocated_ids(db):
    return {r[0] for r in db.execute("""
        SELECT question_id FROM adaptive_candidate WHERE initial=1
        UNION
        SELECT question_id FROM exam_question
        WHERE NOT EXISTS (SELECT 1 FROM adaptive_exam
            WHERE adaptive_exam.session_id=exam_question.session_id)
        UNION
        SELECT e.question_id FROM exam_question e JOIN attempt a
            ON a.session_id=e.session_id AND a.position=e.position
    """)}


def _focus_population(db, rows, count, selection_at, retention_policy,
                      weak, due, unseen, coverage_first, include=(), quotas=None):
    if coverage_first and (weak or due or unseen):
        raise ValueError('Coverage-first cannot be combined with explicit focus')
    priority = {r['id'] for r in rows} - allocated_ids(db) if coverage_first else set()
    if unseen:
        if weak or due or include or quotas is not None:
            raise ValueError("Unseen selection cannot be combined with focus, required IDs or quotas")
        allocated = allocated_ids(db)
        rows = [r for r in rows if r["id"] not in allocated]
        if not rows:
            raise NoEligibleQuestions("No unseen questions remain in the selected repertoire")
        count = min(count,len(rows)) if count is not None else len(rows)
    if weak or due:
        if include or quotas is not None:
            raise ValueError('Focused selection cannot use required IDs or quotas')
        ranked = focused_ids(db, (r['id'] for r in rows),
            selection_at, retention_policy, weak=weak, due=due)
        if not ranked:
            raise NoEligibleQuestions('No eligible weak or due questions')
        by_revision = {r['id']: r for r in rows}
        rows = [by_revision[qid] for qid in ranked]
        count = min(count, len(rows)) if count is not None else len(rows)
    if count is None:
        count = len(rows)
    if count > len(rows):
        raise ValueError(f"Requested {count} questions; only {len(rows)} available")
    return rows, count, priority


def _population_sampler(db, rows, priority, selection_at, retention_policy,
                        rng, coverage_first, weak, due, retention_at):
    weights = selection_weights(db, (r['id'] for r in rows), selection_at, retention_policy) if (coverage_first or weak or due or retention_at is not None) else None
    def sample(items, n):
        if coverage_first:
            fresh = [r for r in items if r['id'] in priority]
            first = rng.sample(fresh, min(n, len(fresh)))
            rest = [r for r in items if r['id'] not in priority]
            return first + weighted_sample(rest, n-len(first), weights, rng, key=lambda r: r['id']) if n > len(first) else first
        return weighted_sample(items, n, weights, rng, key=lambda r: r['id']) if weights is not None else rng.sample(items, n)
    return weights, sample


@dataclass(frozen=True)
class ScopedSelection:
    """Format-independent initial population and its reproducible selection record.

    Not an executable examination snapshot: answer/presentation and session
    scope integration are separate subsequent steps.
    """
    question_ids: tuple[int, ...]
    telemetry: dict


def select_scoped_ids(path, count, program_code, qualification_codes, *,
                      synthetic=False, as_of=None, seed=None,
                      shuffle_questions=True, retention_at=None,
                      retention_policy=RetentionPolicy(), weak=False, due=False,
                      unseen=False, coverage_first=False):
    """Select distinct eligible question revisions using the existing learning policy.

    Qualification combinations here are explicitly supplied by the caller.
    Acquisition/configuration policy and formal-profile quotas are not yet
    exposed through this internal study-selection API.
    """
    with closing(connect(path)) as db:
        db.execute("BEGIN")
        return _select_scoped_ids(db, count, program_code, qualification_codes,
            synthetic=synthetic, as_of=as_of, seed=seed,
            shuffle_questions=shuffle_questions, retention_at=retention_at,
            retention_policy=retention_policy, weak=weak, due=due,
            unseen=unseen, coverage_first=coverage_first)


def _select_scoped_ids(db, count, program_code, qualification_codes, *,
                      synthetic=False, as_of=None, seed=None,
                      shuffle_questions=True, retention_at=None,
                      retention_policy=RetentionPolicy(), weak=False, due=False,
                      unseen=False, coverage_first=False, new_only=False):
    """Transaction-bound selection for atomic session creation."""
    from .catalog import eligible_memberships
    if count is not None and (type(count) is not int or count < 1):
        raise ValueError("Question count must be positive")
    day = as_of or date.today().isoformat()
    selection_at = retention_at or datetime.now(timezone.utc)
    rng = random.Random(seed)
    # Match the radio engine's question RNG stream, reserving the answer seed.
    rng.getrandbits(128)
    memberships = eligible_memberships(db, program_code, qualification_codes,
                                       as_of=day, synthetic=synthetic)
    rows = [{"id": qid} for qid in sorted({qid for ids in memberships.values() for qid in ids})]
    if new_only:
        fresh = unattempted_ids(db, (r["id"] for r in rows))
        rows = [r for r in rows if r["id"] in fresh]
        if not rows:
            raise NoEligibleQuestions("You have answered every question in this selection.")
    rows, count, priority = _focus_population(db, rows, count, selection_at,
        retention_policy, weak, due, unseen, coverage_first)
    weights, sample = _population_sampler(db, rows, priority, selection_at,
        retention_policy, rng, coverage_first, weak, due, retention_at)
    selected = [row["id"] for row in sample(rows, count)]
    if not shuffle_questions:
        selected.sort()
    return ScopedSelection(tuple(selected), {
        "version": 2, "program": program_code, "qualifications": list(memberships),
        "as_of": day, "synthetic": synthetic, "at": selection_at.isoformat(),
        "memberships": {code: list(ids) for code, ids in memberships.items()},
        "mode": "coverage-first" if coverage_first else ("weighted" if weights is not None else "uniform"),
        "priority": sorted(priority), "weak": weak, "due": due, "unseen": unseen,
        "eligible": [[row["id"], weights[row["id"]] if weights is not None else 1.0] for row in rows],
        "selected": selected, "ordered": not shuffle_questions,
    })


def select_questions(path, count, classes, *, synthetic=False, as_of=None,
                     seed=None, shuffle_questions=True, shuffle_answers=True,
                     include=(), quotas=None, retention_at=None, retention_policy=RetentionPolicy(), weak=False, due=False, unseen=False, coverage_first=False):
    """Select without replacement from the latest effective revision per class."""
    classes = tuple(dict.fromkeys(classes))
    if not classes or any(c not in ("T", "G", "E") for c in classes):
        raise ValueError("Select valid license classes")
    if count is not None and (type(count) is not int or count < 1):
        raise ValueError("Question count must be positive")
    selection_at = retention_at or datetime.now(timezone.utc)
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
        rows, count, priority = _focus_population(db, rows, count, selection_at, retention_policy,
                                                 weak, due, unseen, coverage_first, include, quotas)
        include = tuple(include)
        by_id = {r["official_id"]: r for r in rows}
        if len(set(include)) != len(include) or len(include) > count:
            raise ValueError("Invalid required question count or duplicate IDs")
        missing = set(include) - by_id.keys()
        if missing:
            raise ValueError("Unavailable required questions: " + ", ".join(sorted(missing)))
        selected = [by_id[i] for i in include]
        remaining = [r for r in rows if r["official_id"] not in include]
        weights, sample = _population_sampler(db, rows, priority, selection_at, retention_policy,
                                              rng, coverage_first, weak, due, retention_at)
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
    return SelectedQuestions(questions, {
        'version': 1, 'at': selection_at.isoformat(),
        'mode': 'coverage-first' if coverage_first else ('weighted' if weights is not None else 'uniform'),
        'priority': sorted(priority),
        'weak': weak, 'due': due, 'unseen': unseen, 'classes': list(classes),
        'quotas': quotas, 'required': list(include),
        'eligible': [[r['id'], weights[r['id']] if weights is not None else 1.0] for r in rows],
        'selected': [q.id for q in questions],
        'ordered': not shuffle_questions,
    })

def parse_answer(value):
    match = re.fullmatch(r"([A-D])-?([CREG])", value.strip().upper())
    if not match:
        raise ValueError("Enter A-D followed by C, R, E or G")
    return match.groups()

def evaluate(question, value):
    """Compatibility adapter for persisted radio-style CREG attempts."""
    displayed, confidence = parse_answer(value)
    result = evaluate_learning(ChoiceKey(SINGLE_CHOICE, (question.correct_choice,)),
                               tuple(c[0] for c in question.choices),
                               ChoiceResponse((ord(displayed)-ord("A")+1,)),
                               confidence)
    return Attempt(question, displayed, result.answer.original_ids[0],
                   result.confidence, result.correct)

def statistics(attempts, *, memberships=None):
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
    if memberships is not None:
        classes = {c:summarize([a for a in attempts if a.question.id in set_ids])
                   for c,set_ids in ((code,set(ids)) for code,ids in memberships.items())}
    else:
        classes = {c:summarize([a for a in attempts if a.question.license_class == c])
                   for c in "TGE"}
    return {"overall":summarize(attempts),"classes":classes}
