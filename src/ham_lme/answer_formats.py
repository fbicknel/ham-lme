"""Format-neutral answer evaluation; no confidence or UI encoding in scoring.

Choice IDs are immutable original identifiers. Display positions are one-based
indices into the actual presented order, not original choice labels.
Only the two approved choice formats are operational in this layer.
"""
from dataclasses import dataclass
from types import MappingProxyType


SINGLE_CHOICE = "single-choice"
MULTIPLE_SELECTION = "multiple-selection"


def _identifier(value):
    return isinstance(value, str) and bool(value.strip()) and value == value.strip() and "\x00" not in value


def _ids(values, label):
    if not isinstance(values, tuple) or not values or any(not _identifier(v) for v in values):
        raise ValueError("Invalid " + label)
    if len(set(values)) != len(values):
        raise ValueError("Duplicate " + label)
    return values


@dataclass(frozen=True)
class ChoiceKey:
    kind: str
    correct_ids: tuple[str, ...]

    def __post_init__(self):
        if not isinstance(self.kind, str) or self.kind not in _HANDLERS:
            raise ValueError("Unsupported answer format")
        _ids(self.correct_ids, "correct choice IDs")
        _HANDLERS[self.kind].validate_key(self.correct_ids)


@dataclass(frozen=True)
class ChoiceResponse:
    positions: tuple[int, ...]

    def __post_init__(self):
        if (not isinstance(self.positions, tuple) or not self.positions
                or any(type(p) is not int or p < 1 for p in self.positions)):
            raise ValueError("Select positive integer display positions")
        if len(set(self.positions)) != len(self.positions):
            raise ValueError("Duplicate display position")


@dataclass(frozen=True)
class ChoiceEvaluation:
    kind: str
    displayed_positions: tuple[int, ...]
    original_ids: tuple[str, ...]
    correct: bool


class _SingleChoice:
    @staticmethod
    def validate_key(ids):
        if len(ids) != 1:
            raise ValueError("Single choice requires exactly one correct ID")

    @staticmethod
    def score(correct_ids, selected_ids):
        if len(selected_ids) != 1:
            raise ValueError("Single choice requires exactly one selection")
        return selected_ids == correct_ids


class _MultipleSelection:
    @staticmethod
    def validate_key(ids):
        # A nonempty set of one or more correct IDs is valid.
        pass

    @staticmethod
    def score(correct_ids, selected_ids):
        # Exact-set, all-or-nothing correctness. Partial credit is not inferred.
        return set(selected_ids) == set(correct_ids)


_HANDLERS = MappingProxyType({
    SINGLE_CHOICE: _SingleChoice(),
    MULTIPLE_SELECTION: _MultipleSelection(),
})


def evaluate_choice(key, displayed_ids, response):
    """Evaluate an explicit response against the actual presented choice order.

    Both answer formats share position/identity validation. Choice count is
    independent of the four-letter radio encoding, with at least two options.
    Responses are normalized to display order; multiple selection is unordered.
    """
    if not isinstance(key, ChoiceKey) or not isinstance(response, ChoiceResponse):
        raise ValueError("Expected choice answer key and response")
    ids = _ids(displayed_ids, "displayed choice IDs")
    if len(ids) < 2:
        raise ValueError("At least two displayed choices are required")
    if not set(key.correct_ids) <= set(ids):
        raise ValueError("Correct choice ID missing from presented choices")
    positions = tuple(sorted(response.positions))
    if positions[-1] > len(ids):
        raise ValueError("Display position out of range")
    selected = tuple(ids[p-1] for p in positions)
    correct = _HANDLERS[key.kind].score(key.correct_ids, selected)
    return ChoiceEvaluation(key.kind, positions, selected, correct)


def validate_confidence(confidence):
    """Learning confidence is independent of answer identity and correctness."""
    if not isinstance(confidence, str) or confidence not in ("C", "R", "E", "G"):
        raise ValueError("Learning confidence must be C, R, E or G")
    return confidence


@dataclass(frozen=True)
class LearningEvaluation:
    answer: ChoiceEvaluation
    confidence: str

    def __post_init__(self):
        if not isinstance(self.answer, ChoiceEvaluation):
            raise ValueError("Expected evaluated answer")
        validate_confidence(self.confidence)

    @property
    def correct(self):
        return self.answer.correct


def evaluate_learning(key, displayed_ids, response, confidence):
    """Combine typed answer evaluation with explicitly supplied CREG evidence."""
    validate_confidence(confidence)
    return LearningEvaluation(evaluate_choice(key, displayed_ids, response), confidence)
