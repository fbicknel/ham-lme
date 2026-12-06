import json
import pytest
from contextlib import closing
from ham_lme.database import connect
from ham_lme.engine import select_questions
from ham_lme.instruction import list_articles, article_revision
from ham_lme.instruction_exchange import fingerprint, import_article


def test_import_article(sample_db, tmp_path):
    # The synthetic figure fixture has no embedded image; select a complete item.
    q = next(q for q in select_questions(sample_db, None, "T", synthetic=True)
             if not q.figure)
    with closing(connect(sample_db)) as db:
        digest = fingerprint(db, q.id)
    data = dict(version=1, title="Lesson", body="Explanation", provenance="Local",
                license="Private", references=[], questions=[dict(
                    license_class=q.license_class, revision=q.revision,
                    official_id=q.official_id, fingerprint=digest)])
    source = tmp_path / "lesson.json"
    source.write_text(json.dumps(data))
    aid, revision = import_article(sample_db, source)
    assert revision == 1
    assert article_revision(sample_db, aid)["question_ids"] == [q.id]
    data["questions"][0]["fingerprint"] = "wrong"
    source.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        import_article(sample_db, source)
    assert len(list_articles(sample_db)) == 1
