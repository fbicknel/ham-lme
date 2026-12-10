"""Staged source acquisition regressions using real schema and installer."""
from contextlib import closing
from dataclasses import replace
from hashlib import sha256
import json

import pytest

from ham_lme import database, source_stage
from ham_lme.pool_ingest import Assignment, QuestionRecord, SourceRevision, install_revision

Q = QuestionRecord("q1", "1", "Question?", (("A","one"),("B","two"),
                   ("C","three"),("D","four")), "A", "page 1")
P = SourceRevision("fixture", "1", "fixture document", (Q,), divisible=True,
                   effective_from="2026-01-01", effective_to="2026-12-31")
RAW = b"fixture original bytes"
A = Assignment("amateur-radio", "T", questions=("q1",))


def snapshot(path):
    with closing(database.connect(path)) as db:
        return {r[0]: [tuple(x) for x in db.execute(
            'SELECT * FROM "' + r[0] + '" ORDER BY rowid')]
                for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def test_stage_review_commit_exact_bytes_and_assignment(sample_db, tmp_path):
    candidate = tmp_path / "candidate.json"
    before = snapshot(sample_db)
    report = source_stage.stage(sample_db, candidate, P, RAW, assignments=(A,))
    assert snapshot(sample_db) == before
    assert report == source_stage.review(candidate)
    assert report["added"] == ["q1"]
    assert report["population"] == {"active":1,"deprecated":0,"retired":0,"archived":0}
    assert report["checksum"] == sha256(RAW).hexdigest()
    assert report["assignments"][0]["questions"] == ["q1"]
    pid = source_stage.commit(sample_db, candidate)
    assert not candidate.exists()
    with closing(database.connect(sample_db)) as db:
        assert db.execute("SELECT source_checksum FROM generalized_pool_provenance WHERE pool_id=?",
                          (pid,)).fetchone()[0] == report["checksum"]
        assert db.execute("SELECT source_question FROM qualification_source_question").fetchone()[0] == "q1"
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_local_adapter_receives_original_bytes_and_uri(sample_db, tmp_path):
    document = tmp_path / "source file"
    document.write_bytes(RAW)
    candidate = tmp_path / "candidate.json"
    def adapter(raw, uri):
        assert raw == RAW and uri == document.as_uri()
        return replace(P, source=uri)
    report = source_stage.stage_local(sample_db, candidate, document, adapter)
    document.write_bytes(b"changed after staging")
    assert report["source"] == document.as_uri()
    pid = source_stage.commit(sample_db, candidate)
    with closing(database.connect(sample_db)) as db:
        assert db.execute("SELECT source_checksum FROM generalized_pool_provenance WHERE pool_id=?",
                          (pid,)).fetchone()[0] == sha256(RAW).hexdigest()


def test_revision_review_status_and_subset_pending(sample_db, tmp_path):
    install_revision(sample_db, P, RAW, assignments=(A,))
    candidate = tmp_path / "candidate.json"
    q2 = replace(Q, source_question="q2")
    revision = replace(P, revision="2", effective_from="2027-01-01",
                       effective_to="2027-12-31", questions=(
                           replace(Q, source_revision="2", wording="Revised?",
                                   status="deprecated"), q2))
    before = snapshot(sample_db)
    report = source_stage.stage(sample_db, candidate, revision, b"revision 2")
    assert report["added"] == ["q2"]
    assert report["changed"] == report["status_changed"] == ["q1"]
    assert report["pending_subset_reviews"] == [["amateur-radio","T","q2"]]
    assert snapshot(sample_db) == before
    source_stage.commit(sample_db, candidate)
    with closing(database.connect(sample_db)) as db:
        assert db.execute("SELECT decision FROM new_question_review").fetchone()[0] == "pending"


@pytest.mark.parametrize("problem", ["unknown qualification", "missing identity", "conflicting revision"])
def test_validation_failure_leaves_no_candidate_or_db_changes(sample_db, tmp_path, problem):
    candidate = tmp_path / "candidate.json"
    install_revision(sample_db, P, RAW)
    source, raw, assignments = P, RAW, ()
    if problem == "unknown qualification":
        assignments = (Assignment("missing","missing"),)
    elif problem == "missing identity":
        source = replace(P, revision="2", questions=(replace(Q, source_question="other"),))
        raw = b"new"
    else:
        raw = b"conflicting bytes"
    before = snapshot(sample_db)
    with pytest.raises(ValueError):
        source_stage.stage(sample_db, candidate, source, raw, assignments=assignments)
    assert snapshot(sample_db) == before
    assert not candidate.exists()


def test_stale_candidate_rejected_and_retained(sample_db, tmp_path):
    candidate = tmp_path / "candidate.json"
    source_stage.stage(sample_db, candidate, P, RAW)
    install_revision(sample_db, replace(P, source_namespace="another"), b"other")
    before = snapshot(sample_db)
    with pytest.raises(ValueError, match="baseline changed"):
        source_stage.commit(sample_db, candidate)
    assert snapshot(sample_db) == before and candidate.exists()


def test_candidate_tamper_detected(sample_db, tmp_path):
    candidate = tmp_path / "candidate.json"
    source_stage.stage(sample_db, candidate, P, RAW)
    envelope = json.loads(candidate.read_text())
    envelope["payload"]["source"]["revision"] = "tampered"
    candidate.write_text(json.dumps(envelope))
    before = snapshot(sample_db)
    with pytest.raises(ValueError, match="checksum"):
        source_stage.review(candidate)
    with pytest.raises(ValueError, match="checksum"):
        source_stage.commit(sample_db, candidate)
    assert snapshot(sample_db) == before and candidate.exists()


def test_review_recomputed_not_trusted(sample_db, tmp_path):
    candidate = tmp_path / "candidate.json"
    source_stage.stage(sample_db, candidate, P, RAW)
    envelope = json.loads(candidate.read_text())
    envelope["payload"]["report"]["added"] = []
    envelope["checksum"] = sha256(source_stage._encoded(envelope["payload"])).hexdigest()
    candidate.write_text(json.dumps(envelope))
    before = snapshot(sample_db)
    with pytest.raises(ValueError, match="review changed"):
        source_stage.commit(sample_db, candidate)
    assert snapshot(sample_db) == before and candidate.exists()


def test_discard_and_no_overwrite(sample_db, tmp_path):
    candidate = tmp_path / "candidate.json"
    before = snapshot(sample_db)
    source_stage.stage(sample_db, candidate, P, RAW)
    with pytest.raises(FileExistsError):
        source_stage.stage(sample_db, candidate, P, RAW)
    with pytest.raises(ValueError, match="overwrite database"):
        source_stage.stage(sample_db, sample_db, P, RAW)
    source_stage.discard(candidate)
    source_stage.discard(candidate)
    assert snapshot(sample_db) == before and not candidate.exists()


def test_learner_evidence_does_not_invalidate_candidate(sample_db, tmp_path):
    candidate = tmp_path / "candidate.json"
    source_stage.stage(sample_db, candidate, P, RAW)
    with closing(database.connect(sample_db)) as db, db:
        qid = db.execute("SELECT id FROM question LIMIT 1").fetchone()[0]
        db.execute("INSERT OR REPLACE INTO question_mastery VALUES (?,'mastered',4)", (qid,))
    source_stage.commit(sample_db, candidate)
    with closing(database.connect(sample_db)) as db:
        assert db.execute("SELECT status FROM question_mastery WHERE question_id=?",
                          (qid,)).fetchone()[0] == "mastered"
