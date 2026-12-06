import sqlite3
import pytest
from ham_lme.engine import select_questions
from ham_lme.instruction import save_revision, article_revision, articles_for_question


def test_instruction_revisions(sample_db):
    a, b = [q.id for q in select_questions(sample_db, 2, "T", synthetic=True)]
    aid, rev = save_revision(sample_db, "Lesson", "Original", [a, b],
                             provenance="Local author", license="Private")
    assert rev == 1
    assert articles_for_question(sample_db, a)[0]["article_id"] == aid
    assert save_revision(sample_db, "Lesson", "Edited", [b],
                         provenance="Local author", license="Private",
                         article_id=aid, expected_revision=1) == (aid, 2)
    assert article_revision(sample_db, aid, 1)["body"] == "Original"
    assert article_revision(sample_db, aid)["question_ids"] == [b]
    assert articles_for_question(sample_db, a) == []
    with pytest.raises(ValueError):
        save_revision(sample_db, "Lesson", "Stale", [b], provenance="Local",
                      license="Private", article_id=aid, expected_revision=1)


def test_instruction_atomic_associations(sample_db):
    qid = select_questions(sample_db, 1, "T", synthetic=True)[0].id
    aid, _ = save_revision(sample_db, "Lesson", "Original", [qid],
                           provenance="Local", license="Private")
    with pytest.raises(sqlite3.IntegrityError):
        save_revision(sample_db, "Lesson", "Invalid", [qid, -1],
                      provenance="Local", license="Private",
                      article_id=aid, expected_revision=1)
    assert article_revision(sample_db, aid)["revision"] == 1
    with pytest.raises(ValueError):
        save_revision(sample_db, "Lesson", "Duplicate", [qid, qid],
                      provenance="Local", license="Private")


def test_review_is_revision_specific(sample_db):
    from ham_lme.instruction import record_review, review_history, list_articles
    qid = select_questions(sample_db, 1, "T", synthetic=True)[0].id
    aid, _ = save_revision(sample_db, "Lesson", "Original", [qid],
                           provenance="Local", license="Private")
    assert list_articles(sample_db)[0]["status"] == "draft"
    record_review(sample_db, aid, 1, "reviewed", "Reviewer", "Checked")
    record_review(sample_db, aid, 1, "approved", "Approver", "Accepted")
    assert list_articles(sample_db)[0]["status"] == "approved"
    save_revision(sample_db, "Lesson", "Edited", [qid], provenance="Local",
                  license="Private", article_id=aid, expected_revision=1)
    assert list_articles(sample_db)[0]["status"] == "draft"
    assert [r["status"] for r in review_history(sample_db, aid, 1)] == [
        "reviewed", "approved"]
    assert review_history(sample_db, aid, 2) == []


def test_review_validation(sample_db):
    from ham_lme.instruction import record_review, review_history
    qid = select_questions(sample_db, 1, "T", synthetic=True)[0].id
    aid, _ = save_revision(sample_db, "Lesson", "Original", [qid],
                           provenance="Local", license="Private")
    for revision, status, reviewer, notes in [
        (2, "approved", "Reviewer", "Checked"),
        (1, "unknown", "Reviewer", "Checked"),
        (1, "approved", "", "Checked"),
        (1, "approved", "Reviewer", ""),
    ]:
        with pytest.raises(ValueError):
            record_review(sample_db, aid, revision, status, reviewer, notes)
    assert review_history(sample_db, aid, 1) == []


def test_assisted_presentation(sample_db):
    from ham_lme.session import create_session, next_question, submit
    from ham_lme.instruction import access_instruction
    from ham_lme.database import connect
    from ham_lme.retention import history
    from contextlib import closing
    q = select_questions(sample_db, 1, "T", synthetic=True)[0]
    save_revision(sample_db, "Lesson", "Explanation", [q.id],
                  provenance="Local", license="Private")
    sid = create_session(sample_db, [q])
    position, presented = next_question(sample_db, sid)
    assert access_instruction(sample_db, sid, position)
    letter = next(l for l,c in zip("ABCD", presented.choices) if c[0] == presented.correct_choice)
    submit(sample_db, sid, position, letter+"C", 1)
    assert access_instruction(sample_db, sid, position, after=True)
    with closing(connect(sample_db)) as db:
        evidence = history(db,q.id)[-1]
        assert evidence.correct and evidence.confidence == "C"
        assert evidence.assisted and not evidence.qualifies
        assert db.execute("SELECT status FROM question_mastery WHERE question_id=?", (q.id,)).fetchone()[0] == "reinforcing"


def test_assisted_latency_and_replay(sample_db):
    from contextlib import closing
    from ham_lme.database import connect
    from ham_lme.difficulty import summarize
    from ham_lme.instruction import access_instruction
    from ham_lme.retention import history
    from ham_lme.session import create_session, next_question, submit, discard_session
    q = next(q for q in select_questions(sample_db, None, "T", synthetic=True)
             if not q.figure)
    save_revision(sample_db, "A lesson", "Instruction text", [q.id],
                  provenance="Local", license="Private")
    first = create_session(sample_db, [q])
    pos, shown = next_question(sample_db, first)
    assert access_instruction(sample_db, first, pos)
    correct = next(letter for letter, answer in zip("ABCD", shown.choices)
                   if answer[0] == shown.correct_choice)
    result = submit(sample_db, first, pos, correct + "C", 30)
    assert result.correct and result.confidence == "C"
    with closing(connect(sample_db)) as db:
        row = db.execute("SELECT confidence,timing_quality,elapsed_seconds FROM attempt "
                         "WHERE session_id=? AND position=?", (first,pos)).fetchone()
        assert tuple(row) == ("C", "interrupted", 30)
        evidence = history(db,q.id)
        assert not evidence[-1].qualifies
        stats = summarize(evidence)
        assert stats["first_nonqualifying"] == 1
        assert stats["measured_first_attempts"] == 0
    discard_session(sample_db, first)
    with closing(connect(sample_db)) as db:
        assert db.execute("SELECT 1 FROM question_mastery WHERE question_id=?",
                          (q.id,)).fetchone() is None
        assert db.execute("SELECT 1 FROM instructional_access WHERE session_id=?",
                          (first,)).fetchone() is None


def test_post_answer_instruction_does_not_change_latency(sample_db):
    from contextlib import closing
    from ham_lme.database import connect
    from ham_lme.instruction import access_instruction
    from ham_lme.retention import history
    from ham_lme.session import create_session, next_question, submit
    q = next(q for q in select_questions(sample_db, None, "T", synthetic=True)
             if not q.figure)
    save_revision(sample_db, "A lesson", "Instruction text", [q.id],
                  provenance="Local", license="Private")
    sid = create_session(sample_db, [q])
    pos, shown = next_question(sample_db, sid)
    correct = next(letter for letter, answer in zip("ABCD", shown.choices)
                   if answer[0] == shown.correct_choice)
    submit(sample_db, sid, pos, correct + "C", 12)
    assert access_instruction(sample_db, sid, pos, after=True)
    with closing(connect(sample_db)) as db:
        e = history(db, q.id)[-1]
        assert e.qualifies and not e.assisted
        assert e.timing_quality == "measured"
