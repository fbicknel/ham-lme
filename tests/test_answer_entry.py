from ham_lme.tui import answer_character, choice_labels
from types import SimpleNamespace


def test_invalid_choice_is_not_inserted():
    assert answer_character("", "3", "ABCD") == ("", "Invalid choice. Enter A, B, C, D.")
    assert answer_character("", "d", "ABC")[0] == ""


def test_valid_choice_and_confidence():
    assert answer_character("", "b", "ABCD") == ("B", "")
    assert answer_character("B", "c", "ABCD") == ("BC", "")
    assert answer_character("B", "-", "ABCD") == ("B-", "")
    assert answer_character("B-", "r", "ABCD") == ("B-R", "")


def test_invalid_confidence_and_extra_characters():
    assert answer_character("B", "3", "ABCD")[0] == "B"
    assert answer_character("B-", "a", "ABCD")[0] == "B-"
    assert answer_character("BC", "G", "ABCD")[0] == "BC"


def test_labels_follow_displayed_choice_count():
    assert choice_labels(SimpleNamespace(choices=[1, 2, 3])) == "ABC"
