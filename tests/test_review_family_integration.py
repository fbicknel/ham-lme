"""Integration regression for IIIa review-family acceptance."""
from contextlib import closing

from ham_lme.database import connect
from ham_lme.engine import select_questions
from ham_lme.groups import add_member, create_group, fold_group
from ham_lme.menu import grouped_picker
from ham_lme.selector import Selection
from ham_lme.session import (
    create_session, list_sessions, load_attempts, next_question,
    review_session, submit,
)


def answer(question, correct=True):
    return next(
        letter for letter, choice in zip("ABCD", question.choices)
        if (choice[0] == question.correct_choice) == correct
    ) + "C"


def finish(path, sid):
    while (pending := next_question(path, sid)) is not None:
        position, question = pending
        submit(path, sid, position, answer(question), 1)


def initial_ids(path, sid):
    with closing(connect(path)) as db:
        return {row[0] for row in db.execute(
            "SELECT question_id FROM adaptive_candidate WHERE session_id=? AND initial=1",
            (sid,),
        )}


def test_review_family_population_resume_and_history(sample_db):
    questions = select_questions(sample_db, 3, "T", synthetic=True, seed=42)
    original = create_session(sample_db, questions, name="Original")
    gid = create_group(sample_db, "Coverage", [q.id for q in questions])
    add_member(sample_db, gid, original)
    for i, question in enumerate(questions):
        submit(sample_db, original, i, answer(question, i != 0), 1)
    original_history = load_attempts(sample_db, original)

    # A narrow review must not shrink the population of subsequent full reviews.
    # Use a conventional source so that only the missed item is outstanding.
    # Establish mastery on the other items before creating the outstanding review.
    other = create_session(sample_db, questions[1:], adaptive=True)
    finish(sample_db, other)
    first = review_session(sample_db, original, outstanding=True, name="Focused review")
    assert initial_ids(sample_db, first) == {questions[0].id}
    finish(sample_db, first)
    first_history = load_attempts(sample_db, first)

    second = review_session(sample_db, first, name="Full review")
    assert initial_ids(sample_db, second) == {q.id for q in questions}
    position, question = next_question(sample_db, second)
    submit(sample_db, second, position, answer(question), 1)
    partial = load_attempts(sample_db, second)

    group_key = f"group:{gid}"
    family_key = f"lineage:{original}"
    rows = list_sessions(sample_db, include_archived=True)
    resume = Selection(grouped_picker(sample_db, rows, "resume"))
    assert [item.key for item in resume.visible] == [group_key]
    assert resume.fold(False) == {group_key}
    assert [item.key for item in resume.visible] == [group_key, family_key]
    resume.move(1)
    assert resume.fold(False) == {family_key}
    assert [item.key for item in resume.visible] == [group_key, family_key, str(second)]
    resume.move(1)
    assert resume.result() == str(second)
    assert load_attempts(sample_db, second) == partial
    finish(sample_db, int(resume.result()))

    # Inspect the actual family after all three examinations are complete.
    # The independent mastery-seeding examination remains a separate item.
    fold_group(sample_db, gid, True)
    rows = list_sessions(sample_db, include_archived=True)
    selector = Selection(grouped_picker(sample_db, rows, "review"))
    assert [item.key for item in selector.visible] == [group_key, str(other)]
    selector.fold(False)
    assert [item.key for item in selector.visible] == [group_key, family_key, str(other)]
    selector.move(1)
    selector.fold(False)
    assert [item.key for item in selector.visible] == [
        group_key, family_key, str(original), str(second), str(first), str(other),
    ]
    for expected in (original, second, first):
        selector.move(1)
        assert selector.result() == str(expected)
    selector.fold(True)
    assert [item.key for item in selector.visible] == [group_key, family_key, str(other)]
    selector.move(-1)
    selector.fold(True)
    assert [item.key for item in selector.visible] == [group_key, str(other)]

    by_id = {row["id"]: row for row in rows}
    assert by_id[first]["source_session_id"] == original
    assert by_id[second]["source_session_id"] == first
    assert all(by_id[sid]["completed"] for sid in (original, first, second))
    assert load_attempts(sample_db, original) == original_history
    assert load_attempts(sample_db, first) == first_history
