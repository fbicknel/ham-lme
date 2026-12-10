"""Deterministic normalized ingestion regressions; all content is original."""
from contextlib import closing
from dataclasses import replace
from hashlib import sha256
import sqlite3

import pytest

from ham_lme import database, catalog
from ham_lme.pool_ingest import QuestionRecord, PoolRevision, install_revision
from ham_lme.engine import select_scoped_ids, select_questions

DAY = "2026-12-10"
RAW = b"original fictional provider document"
Q = QuestionRecord("shared","1","What is two plus two?",
                   (("A","4"),("B","5"),("C","6"),("D","7")),
                   "A","source page 1")
POOL = PoolRevision("aaa","ASE","2026","2026-01-01","2026-12-31",
                    "aaa-provider","practice","original fixture",(Q,))


@pytest.fixture
def db_path(sample_db):
    with closing(database.connect(sample_db)) as db, db:
        for program in ("aaa","other"):
            db.execute("INSERT INTO program VALUES (?,?)",(program,program))
            for code in ("ASE","ESA","T"):
                db.execute("INSERT INTO qualification VALUES (?,?,?,0)",(program,code,code))
    return sample_db


def members(path, code="ASE", *, program="aaa", day=DAY, synthetic=False):
    with closing(database.connect(path)) as db:
        return catalog.eligible_question_ids(db,program,[code],as_of=day,synthetic=synthetic)


def state(path):
    with closing(database.connect(path)) as db:
        return {table: db.execute("SELECT count(*) FROM "+table).fetchone()[0]
                for table in ("pool","question","choice","question_source_identity",
                              "shared_pool_question","generalized_pool_provenance",
                              "question_provenance","question_mastery","attempt")}


def test_install_provenance_and_idempotency(db_path):
    before = state(db_path)
    pid = install_revision(db_path,POOL,RAW)
    qid, = members(db_path)
    installed = state(db_path)
    assert installed["question"] == before["question"] + 1
    assert installed["choice"] == before["choice"] + 4
    assert install_revision(db_path,POOL,RAW) == pid
    assert state(db_path) == installed
    with closing(database.connect(db_path)) as db:
        row = db.execute("SELECT * FROM generalized_pool_provenance WHERE pool_id=?",(pid,)).fetchone()
        assert row["source_checksum"] == sha256(RAW).hexdigest()
        assert row["source_namespace"] == POOL.source_namespace
        assert row["source_kind"] == "practice"
        assert len(row["manifest_checksum"]) == 64
        assert db.execute("SELECT citation FROM question_provenance WHERE question_id=?",(qid,)).fetchone()[0] == Q.source_reference
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_explicit_shared_membership_same_source_bytes(db_path):
    first = install_revision(db_path,POOL,RAW)
    second = install_revision(db_path,replace(POOL,qualification_code="ESA",
                             questions=(replace(Q,source_reference="ESA page 2"),)),RAW)
    assert first != second
    qid, = members(db_path)
    assert members(db_path,"ESA") == (qid,)
    selection = select_scoped_ids(db_path,None,"aaa",["ASE","ESA"],as_of=DAY,
                                  seed=3,shuffle_questions=False)
    assert selection.question_ids == (qid,)
    assert selection.telemetry["eligible"] == [[qid,1.0]]
    with closing(database.connect(db_path)) as db:
        assert tuple(db.execute("SELECT pool_id,question_id,source_reference FROM shared_pool_question").fetchone()) == (second,qid,"ESA page 2")


def test_identical_wording_distinct_identity_and_program(db_path):
    install_revision(db_path,POOL,RAW)
    install_revision(db_path,replace(POOL,qualification_code="ESA",
                     questions=(replace(Q,source_question="different"),)),RAW)
    install_revision(db_path,replace(POOL,program_code="other"),RAW)
    assert len({members(db_path)[0],members(db_path,"ESA")[0],
                members(db_path,program="other")[0]}) == 3


def test_new_revision_preserves_old_identity_and_evidence(db_path):
    install_revision(db_path,POOL,RAW)
    old, = members(db_path)
    with closing(database.connect(db_path)) as db, db:
        db.execute("INSERT INTO question_mastery VALUES (?,'mastered',4)",(old,))
    newer = replace(POOL,revision="2027",effective_from="2027-01-01",
                    effective_to="2027-12-31",questions=(replace(Q,source_revision="2",
                    wording="What is 1 + 3?"),))
    install_revision(db_path,newer,b"revision two")
    new, = members(db_path,day="2027-01-02")
    assert new != old and members(db_path) == (old,)
    with closing(database.connect(db_path)) as db:
        assert tuple(db.execute("SELECT * FROM question_mastery WHERE question_id=?",(old,)).fetchone()) == (old,"mastered",4)
        assert db.execute("SELECT wording FROM question WHERE id=?",(old,)).fetchone()[0] == Q.wording
        assert not db.execute("SELECT 1 FROM question_mastery WHERE question_id=?",(new,)).fetchone()


def test_conflicting_shared_revision_rolls_back_entire_pool(db_path):
    install_revision(db_path,POOL,RAW)
    before = state(db_path)
    first = replace(Q,source_question="new")
    conflicting = replace(Q,wording="Different content")
    with pytest.raises(ValueError,match="Conflicting source question revision"):
        install_revision(db_path,replace(POOL,qualification_code="ESA",
                         questions=(first,conflicting)),RAW)
    assert state(db_path) == before and members(db_path,"ESA") == ()


@pytest.mark.parametrize("change", [
    {"wording":"Changed"}, {"correct_choice":"B"}, {"shuffle_safe":True},
    {"choices":(("A","changed"),("B","5"),("C","6"),("D","7"))},
])
def test_conflicting_content_fields(db_path,change):
    install_revision(db_path,POOL,RAW)
    before = state(db_path)
    with pytest.raises(ValueError,match="Conflicting source question revision"):
        install_revision(db_path,replace(POOL,qualification_code="ESA",
                         questions=(replace(Q,**change),)),RAW)
    assert state(db_path) == before


def test_conflicting_reinstall_and_lineage(db_path):
    install_revision(db_path,POOL,RAW)
    before = state(db_path)
    for candidate, raw, message in (
        (POOL,b"different source","Conflicting installed pool revision"),
        (replace(POOL,source="another"),RAW,"Conflicting installed pool revision"),
        (replace(POOL,revision="new",source_namespace="other"),RAW,"Conflicting provider"),
        (replace(POOL,revision="new",source_kind="official"),RAW,"Conflicting provider"),
        (replace(POOL,revision="earlier",effective_from="2025-01-01"),RAW,"chronological"),
    ):
        with pytest.raises(ValueError,match=message):
            install_revision(db_path,candidate,raw)
        assert state(db_path) == before


@pytest.mark.parametrize("changes", [
    {"questions":()}, {"questions":(Q,Q)}, {"effective_from":"20261210"},
    {"effective_to":"2025-01-01"}, {"qualification_code":"missing"},
    {"source_kind":"unknown"}, {"program_code":"amateur-radio"},
    {"questions":(replace(Q,choices=Q.choices[:2]),)},
    {"questions":(replace(Q,correct_choice=""),)},
    {"questions":(replace(Q,source_reference=" "),)},
])
def test_invalid_normalized_data_atomic(db_path,changes):
    before = state(db_path)
    with pytest.raises(ValueError):
        install_revision(db_path,replace(POOL,**changes),RAW)
    assert state(db_path) == before


def test_synthetic_and_radio_isolation(db_path):
    install_revision(db_path,replace(POOL,qualification_code="T",source_kind="synthetic"),RAW)
    fake, = members(db_path,"T",synthetic=True)
    assert members(db_path,"T") == ()
    install_revision(db_path,replace(POOL,qualification_code="T"),RAW)
    real, = members(db_path,"T")
    assert fake != real
    radio = select_questions(db_path,None,"T",synthetic=True,as_of=DAY,seed=1)
    assert len(radio) == 10 and not {fake,real}.intersection(q.id for q in radio)


def test_manifest_order_is_not_identity(db_path):
    other = replace(Q,source_question="another")
    pool = replace(POOL,questions=(Q,other))
    pid = install_revision(db_path,pool,RAW)
    assert install_revision(db_path,replace(pool,questions=(other,Q)),RAW) == pid
    assert len(members(db_path)) == 2


def test_schema23_upgrade_preserves_pool_and_evidence(tmp_path,monkeypatch):
    path = tmp_path/"upgrade.db"
    migrations = database.MIGRATIONS
    with monkeypatch.context() as patch:
        patch.setattr(database,"MIGRATIONS",migrations[:23])
        from ham_lme.synthetic import seed
        seed(path)
    before = state_without_ingest(path)
    assert database.migrate(path) == [24]
    assert database.migrate(path) == []
    assert state_without_ingest(path) == before
    with closing(database.connect(path)) as db:
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    assert len(list(tmp_path.glob("upgrade.db.schema-23-*.bak"))) == 1


def state_without_ingest(path):
    with closing(database.connect(path)) as db:
        return {table:[tuple(r) for r in db.execute("SELECT * FROM "+table+" ORDER BY rowid")]
                for table in ("pool","question","choice","question_source_identity",
                              "shared_pool_question","question_mastery","attempt")}
