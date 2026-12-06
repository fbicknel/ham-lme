import random
import pytest
from ham_lme.selection_analysis import probabilities, selection_report
from ham_lme.engine import select_questions
from ham_lme.session import create_session


def test_uniform_and_required():
    data = dict(eligible=[[1,1],[2,1],[3,1]], selected=[1,2], required=["A"])
    identities = {1:("T","A"),2:("T","B"),3:("T","C")}
    assert probabilities(data, identities, 100, random.Random(42)) == {1:1,2:.5,3:.5}


def test_weighted_replay():
    data = dict(eligible=[[1,1],[2,3]], selected=[2])
    identities = {1:("T","A"),2:("T","B")}
    result = probabilities(data, identities, 4000, random.Random(42))
    assert result[2] == pytest.approx(.75, abs=.03)
    assert sum(result.values()) == pytest.approx(1)


def test_quotas():
    data = dict(eligible=[[1,1],[2,1],[3,1]], selected=[1,3], quotas={"T":1,"G":1})
    identities = {1:("T","A"),2:("T","B"),3:("G","C")}
    assert probabilities(data, identities, 100, random.Random(42)) == {1:.5,2:.5,3:1}


def test_report_read_only(sample_db):
    questions = select_questions(sample_db, 2, "T", synthetic=True, seed=42)
    create_session(sample_db, questions)
    create_session(sample_db, list(questions))
    before = sample_db.read_bytes()
    report = selection_report(sample_db)
    assert report["sessions"] == report["skipped_sessions"] == 1
    assert sum(r["expected"] for r in report["questions"]) == pytest.approx(2)
    assert sum(r["observed"] for r in report["questions"]) == 2
    assert sample_db.read_bytes() == before


def test_coverage_first_replay():
    data = dict(mode="coverage-first", priority=[1,2], eligible=[[1,1],[2,5],[3,1],[4,1]], selected=[1,2,3])
    identities = {i:("T",str(i)) for i in range(1,5)}
    assert probabilities(data, identities, 100, random.Random(42)) == {1:1,2:1,3:.5,4:.5}
    data["selected"] = [1]
    assert probabilities(data, identities, 100, random.Random(42)) == {1:.5,2:.5,3:0,4:0}
