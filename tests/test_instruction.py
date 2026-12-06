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
