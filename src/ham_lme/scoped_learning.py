"""Execute scoped Learning sessions through the existing engine."""
from contextlib import closing
from dataclasses import asdict
import random

from .recommended_settings import INTERVALS

from .database import connect
from .engine import Question, SelectedQuestions, _select_scoped_ids
from .program_scope import validate_selection
from .question_presentation import SessionChoice, _read
from .retention_policy import RetentionPolicy
from .session import _create_session
from .session_scope import _save


def _snapshot(db, qid, memberships, answer_rng, shuffle_answers):
    row = db.execute("""SELECT q.*,p.revision FROM question q
        JOIN pool p ON p.id=q.pool_id WHERE q.id=?""", (qid,)).fetchone()
    if row is None or row["withdrawn"]:
        raise ValueError("Unavailable scoped question")
    label = next(c for c, ids in memberships.items() if qid in ids)
    if row["correct_choice"] is None:
        shown = _read(db,qid,shuffle_answers=shuffle_answers,rng=answer_rng)
        return SessionChoice(qid,shown.official_id,label,shown.revision,shown.wording,
                             shown.choices,shown.key,shown.figure,bool(row["shuffle_safe"]))
    choices = [tuple(c) for c in db.execute(
        "SELECT letter,wording FROM choice WHERE question_id=? ORDER BY letter", (qid,))]
    if row is None or row["withdrawn"] or tuple(c[0] for c in choices) != tuple("ABCD"):
        raise ValueError("Scoped question requires four current labeled choices")
    if shuffle_answers and row["shuffle_safe"]:
        answer_rng.shuffle(choices)
    # Compatibility label only; the immutable scope records all memberships.
    return Question(qid,row["official_id"],label,row["revision"],row["wording"],
                    tuple(choices),row["correct_choice"],row["figure"])


def create_scoped_session(path, count, qualification_codes, *, program_code=None,
                          synthetic=False, as_of=None, seed=None, adaptive=False,
                          mastery_policy=None, shuffle_questions=True, shuffle_answers=True,
                          name=None, presentation_options=None, retention_at=None,
                          retention_policy=RetentionPolicy(), weak=False, due=False,
                          unseen=False, coverage_first=False, recommended_interval=None,
                          learning_focus=None):
    """Select, snapshot and create atomically within the configured learning scope.

    Adaptive mixers are limited to the same frozen distinct repertoire.
    Explicit program selection is optional; the active database preference
    supplies the default. Retakes and reviews inherit the saved scope.
    """
    if learning_focus is not None:
        from .focus import MODES
        if (not isinstance(learning_focus, str) or learning_focus not in MODES or
                not adaptive or count is not None or weak or due or unseen or coverage_first or
                (learning_focus == "recommended") != (recommended_interval is not None)):
            raise ValueError("Invalid Learning focus")
        weak = learning_focus == "weak"
        due = learning_focus == "due"
    if recommended_interval is not None:
        if type(recommended_interval) is not int or recommended_interval not in INTERVALS:
            raise ValueError("Unsupported Recommended Learning interval")
        if not adaptive or count is not None or weak or due or unseen or coverage_first:
            raise ValueError("Recommended Learning requires the full adaptive scope")
    if type(synthetic) is not bool:
        raise ValueError("Expected boolean synthetic population flag")
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        program, codes = validate_selection(db, qualification_codes,
                                            program_code=program_code)
        selection = _select_scoped_ids(db,count,program,codes,synthetic=synthetic,
            as_of=as_of,seed=seed,shuffle_questions=shuffle_questions,
            retention_at=retention_at,retention_policy=retention_policy,
            weak=weak,due=due,unseen=unseen,coverage_first=coverage_first,
            new_only=learning_focus == "new")
        telemetry = selection.telemetry
        if learning_focus is not None:
            telemetry["learning_focus"] = learning_focus
        if recommended_interval is not None:
            telemetry["recommended_interval"] = recommended_interval
            telemetry["recommended_retention"] = asdict(retention_policy)
        memberships = telemetry["memberships"]
        answer_rng = random.Random(random.Random(seed).getrandbits(128))
        def snapshot(qid):
            return _snapshot(db,qid,memberships,answer_rng,
                             shuffle_answers and not adaptive)
        chosen = set(selection.question_ids)
        questions = SelectedQuestions([snapshot(qid) for qid in selection.question_ids],
                                      telemetry)
        wider = [snapshot(qid) for qid in sorted({i for ids in memberships.values() for i in ids}-chosen)] if adaptive else ()
        sid = _create_session(db,questions,adaptive=adaptive,mastery_policy=mastery_policy,
                              wider=wider,shuffle_answers=shuffle_answers,name=name,
                              presentation_options=presentation_options,
                              focused=True if learning_focus == "new" else None)
        _save(db,sid,telemetry)
        return sid
