"""Serializable immutable choice presentations, independent of sessions."""
from contextlib import closing
from dataclasses import asdict, dataclass
import json
import random

from .answer_formats import ChoiceKey, ChoiceResponse, SINGLE_CHOICE, evaluate_choice, evaluate_learning
from .database import connect


@dataclass(frozen=True)
class ChoicePresentation:
    question_id: int
    official_id: str
    revision: str
    wording: str
    choices: tuple[tuple[str, str], ...]
    key: ChoiceKey
    figure: str | None

    def __post_init__(self):
        if (not isinstance(self.choices, tuple)
                or any(not isinstance(c, tuple) or len(c)!=2
                       or not isinstance(c[1],str) or not c[1].strip()
                       for c in self.choices)):
            raise ValueError("Invalid presented choices")
        if not isinstance(self.key, ChoiceKey):
            raise ValueError("Invalid choice key")
        ids = tuple(c[0] for c in self.choices)
        correct_positions = tuple(i for i,c in enumerate(ids,1) if c in self.key.correct_ids)
        evaluate_choice(self.key,ids,ChoiceResponse(correct_positions))

    def evaluate(self, response):
        return evaluate_choice(self.key,tuple(c[0] for c in self.choices),response)

    def evaluate_learning(self,response,confidence):
        return evaluate_learning(self.key,tuple(c[0] for c in self.choices),response,confidence)

    def encode(self):
        return json.dumps({"version":1, **asdict(self)},ensure_ascii=False,sort_keys=True)

    @classmethod
    def decode(cls, snapshot):
        data = json.loads(snapshot)
        if data.pop("version",None)!=1:
            raise ValueError("Unsupported choice presentation version")
        data["choices"] = tuple(tuple(c) for c in data["choices"])
        key = data["key"]
        data["key"] = ChoiceKey(key["kind"],tuple(key["correct_ids"]))
        return cls(**data)


def read_presentation(path, question_id, *, shuffle_answers=False, seed=None):
    """Read an exact retained revision; eligibility is the caller's responsibility."""
    with closing(connect(path)) as db:
        db.execute("BEGIN")
        return _read(db,question_id,shuffle_answers=shuffle_answers,rng=random.Random(seed))


def _read(db, question_id, *, shuffle_answers=False, rng=None):
    row = db.execute("""SELECT q.*,p.revision FROM question q
        JOIN pool p ON p.id=q.pool_id WHERE q.id=?""",(question_id,)).fetchone()
    if row is None:
        raise ValueError("Unknown question revision")
    if row["correct_choice"] is None:
        content = db.execute("SELECT * FROM typed_question_content WHERE question_id=?",
                             (question_id,)).fetchone()
        if content is None:
            raise ValueError("Missing typed question content")
        choices = [tuple(c) for c in json.loads(content["choices"])]
        key = ChoiceKey(content["answer_kind"],tuple(json.loads(content["correct_ids"])))
    else:
        choices = [tuple(c) for c in db.execute(
            "SELECT letter,wording FROM choice WHERE question_id=? ORDER BY letter",(question_id,))]
        key = ChoiceKey(SINGLE_CHOICE,(row["correct_choice"],))
    if shuffle_answers and row["shuffle_safe"]:
        (rng if rng is not None else random).shuffle(choices)
    return ChoicePresentation(question_id,row["official_id"],row["revision"],
                              row["wording"],tuple(choices),key,row["figure"])

@dataclass(frozen=True)
class SessionChoice:
    """Typed session snapshot with compatibility qualification label and frozen shuffle policy."""
    id: int
    official_id: str
    license_class: str
    revision: str
    wording: str
    choices: tuple[tuple[str, str], ...]
    key: ChoiceKey
    figure: str | None
    shuffle_safe: bool

    def __post_init__(self):
        ChoicePresentation(self.id,self.official_id,self.revision,self.wording,
                           self.choices,self.key,self.figure)
        if type(self.shuffle_safe) is not bool:
            raise ValueError("Invalid shuffle policy")

    def evaluate_learning(self,response,confidence):
        return evaluate_learning(self.key,tuple(c[0] for c in self.choices),response,confidence)


@dataclass(frozen=True)
class TypedAttempt:
    question: SessionChoice
    displayed_positions: tuple[int, ...]
    original_ids: tuple[str, ...]
    confidence: str
    correct: bool
