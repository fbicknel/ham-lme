"""Independent source acquisition and exact historical evidence."""
from contextlib import closing
from dataclasses import replace
from hashlib import sha256
import sqlite3

import pytest

from ham_lme import catalog, database
from ham_lme.coverage import scoped_coverage_report
from ham_lme.engine import Question, select_scoped_ids, select_questions
from ham_lme.instruction import save_revision
from ham_lme.instruction_reconcile import pending_reviews, resolve_review
from ham_lme.pool_ingest import (
    Assignment, QuestionRecord, SourceRevision, assign_source,
    decide_new_question, install_revision, pending_new_questions,
)
from ham_lme.session import create_session, next_question, submit

DAY = "2026-12-10"
NEXT = "2027-01-02"
RAW = b"original fictional provider document"
Q = QuestionRecord("shared", "1", "What is two plus two?",
                   (("A","4"),("B","5"),("C","6"),("D","7")),
                   "A", "source page 1")
P = SourceRevision("aaa-provider", "2026", "original fixture", (Q,),
                   effective_from="2026-01-01", effective_to="2026-12-31")
ASE = Assignment("aaa","ASE")
ESA = Assignment("aaa","ESA")
OTHER = Assignment("other","ASE")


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


def source_id(path, pool_id):
    with closing(database.connect(path)) as db:
        return db.execute("SELECT source_id FROM pool WHERE id=?", (pool_id,)).fetchone()[0]


def state(path, tables=None):
    with closing(database.connect(path)) as db:
        if tables is None:
            tables = [r[0] for r in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        result = {}
        for table in tables:
            columns = "*" if table != "pool" else (
                "id,license_class,revision,effective_from,effective_to,source,synthetic,"
                "program_code,generic_qualification,qualification_code")
            result[table] = [tuple(r) for r in db.execute(
                'SELECT '+columns+' FROM "'+table+'" ORDER BY rowid')]
        return result


def publication(source=P, questions=(Q,), **kwargs):
    return replace(source,revision="2027",effective_from="2027-01-01",
                   effective_to="2027-12-31",questions=questions,**kwargs)


def test_unassigned_install_provenance_and_optional_assignment(db_path):
    pid = install_revision(db_path,P,RAW)
    assert members(db_path) == ()
    before = state(db_path)
    assert install_revision(db_path,P,RAW) == pid
    assert state(db_path) == before
    aid = assign_source(db_path,source_id(db_path,pid),ASE)
    assert assign_source(db_path,source_id(db_path,pid),ASE) == aid
    qid, = members(db_path)
    with closing(database.connect(db_path)) as db:
        row = db.execute("SELECT * FROM generalized_pool_provenance WHERE pool_id=?",(pid,)).fetchone()
        assert row["source_checksum"] == sha256(RAW).hexdigest()
        assert row["source_namespace"] == P.source_namespace
        assert db.execute("SELECT citation FROM question_provenance WHERE question_id=?",(qid,)).fetchone()[0] == Q.source_reference
        assert tuple(db.execute("SELECT program_code,qualification_code FROM pool WHERE id=?",(pid,)).fetchone()) == (None,None)
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_cross_program_identity_multiple_sources_and_coverage(db_path):
    install_revision(db_path,P,RAW,assignments=(ASE,ESA,OTHER))
    shared, = members(db_path)
    assert members(db_path,"ESA") == members(db_path,program="other") == (shared,)
    second = replace(P,source_namespace="independent-provider")
    install_revision(db_path,second,b"second",assignments=(ASE,))
    all_ids = members(db_path)
    assert len(all_ids) == 2 and shared in all_ids
    selection = select_scoped_ids(db_path,None,"aaa",["ASE","ESA"],as_of=DAY,
                                  seed=3,shuffle_questions=False)
    assert selection.question_ids == all_ids
    assert selection.telemetry["eligible"] == [[qid,1.0] for qid in all_ids]
    snapshot = Question(shared,Q.source_question,"ASE",P.revision,Q.wording,Q.choices,Q.correct_choice,None)
    sid = create_session(db_path,[snapshot],adaptive=True)
    pos,shown = next_question(db_path,sid)
    label = next(l for l,c in zip("ABCD",shown.choices) if c[0]==shown.correct_choice)
    assert submit(db_path,sid,pos,label+"C",1.0).correct
    report = scoped_coverage_report(db_path,"other",["ASE"],as_of=DAY)
    assert (report["population"],report["answered"]) == (1,1)
    report = scoped_coverage_report(db_path,"aaa",["ASE","ESA"],as_of=DAY)
    assert (report["population"],report["answered"]) == (2,1)
    assert report["qualifications"]["ESA"]["answered"] == 1
    with closing(database.connect(db_path)) as db:
        assert db.execute("SELECT status FROM question_mastery WHERE question_id=?",(shared,)).fetchone()[0] == "mastered"


def test_divisibility_is_persisted_and_atomic(db_path):
    before = state(db_path)
    subset = replace(ASE,questions=("shared",))
    with pytest.raises(ValueError,match="indivisible"):
        install_revision(db_path,P,RAW,assignments=(subset,))
    assert state(db_path) == before
    pid = install_revision(db_path,P,RAW)
    before = state(db_path)
    with pytest.raises(ValueError,match="divisibility"):
        install_revision(db_path,replace(P,divisible=True),RAW)
    with pytest.raises(ValueError,match="indivisible"):
        assign_source(db_path,source_id(db_path,pid),subset)
    assert state(db_path) == before


def test_lifecycle_subset_following_and_independent_reviews(db_path):
    retired = replace(Q,source_question="retire")
    deprecated = replace(Q,source_question="deprecate")
    original = replace(P,divisible=True,questions=(Q,retired,deprecated))
    subset = replace(ASE,questions=("shared","retire","deprecate"))
    other = replace(OTHER,questions=("shared",))
    install_revision(db_path,original,RAW,assignments=(subset,ESA,other))
    old = members(db_path,program="other")[0]
    with closing(database.connect(db_path)) as db, db:
        db.execute("INSERT INTO question_mastery VALUES (?,'mastered',4)",(old,))
    modified = replace(Q,source_revision="2",wording="What is 1 + 3?")
    new = replace(Q,source_question="new")
    next_pool = publication(original,(modified,replace(retired,status="retired"),
                                    replace(deprecated,status="deprecated"),new))
    install_revision(db_path,next_pool,b"next")
    reviews = pending_new_questions(db_path)
    assert len(reviews) == 2 and {r["program_code"] for r in reviews} == {"aaa","other"}
    assert all(r["source_question"]=="new" for r in reviews)
    revised, = members(db_path,program="other",day=NEXT)
    assert revised != old
    assert len(members(db_path,day=NEXT)) == 2
    assert len(members(db_path,"ESA",day=NEXT)) == 3
    assert old in members(db_path)
    with closing(database.connect(db_path)) as db:
        assert tuple(db.execute("SELECT * FROM question_mastery WHERE question_id=?",(old,)).fetchone()) == (old,"mastered",4)
        assert not db.execute("SELECT 1 FROM question_mastery WHERE question_id=?",(revised,)).fetchone()
    for r in reviews:
        decide_new_question(db_path,r["assignment_id"],"new",include=r["program_code"]=="aaa")
    assert pending_new_questions(db_path)==[]
    assert len(members(db_path,day=NEXT))==3
    assert members(db_path,program="other",day=NEXT)==(revised,)
    before = state(db_path)
    with pytest.raises(ValueError,match="No pending"):
        decide_new_question(db_path,reviews[0]["assignment_id"],"new",include=True)
    assert state(db_path)==before


def test_unexplained_disappearance_requires_reconciliation(db_path):
    install_revision(db_path,P,RAW,assignments=(ASE,))
    before = state(db_path)
    with pytest.raises(ValueError,match="reconciliation required"):
        install_revision(db_path,publication(questions=(replace(Q,source_question="unrelated"),)),b"next")
    assert state(db_path)==before


@pytest.mark.parametrize("change", [
    {"wording":"Changed"}, {"correct_choice":"B"}, {"shuffle_safe":True},
    {"choices":(("A","changed"),("B","5"),("C","6"),("D","7"))},
])
def test_conflicting_identity_rolls_back_all_rows(db_path,change):
    install_revision(db_path,P,RAW,assignments=(ASE,))
    before = state(db_path)
    new = replace(Q,source_question="new")
    with pytest.raises(ValueError,match="Conflicting source question revision"):
        install_revision(db_path,publication(questions=(new,replace(Q,**change))),b"next")
    assert state(db_path)==before


def test_conflicting_reinstall_and_invalid_assignment_rollback(db_path):
    install_revision(db_path,P,RAW,assignments=(ASE,))
    before = state(db_path)
    with pytest.raises(ValueError,match="Conflicting installed"):
        install_revision(db_path,P,b"different")
    with pytest.raises(ValueError,match="Unknown qualification"):
        install_revision(db_path,publication(),b"next",assignments=(ESA,Assignment("aaa","missing")))
    assert state(db_path)==before


@pytest.mark.parametrize("changes", [
    {"questions":()}, {"questions":(Q,Q)}, {"effective_from":"20261210"},
    {"effective_to":"2025-01-01"}, {"source_kind":"unknown"},
    {"source_namespace":"ncvec:T"}, {"divisible":1},
    {"questions":(replace(Q,choices=Q.choices[:2]),)},
    {"questions":(replace(Q,correct_choice=""),)},
    {"questions":(replace(Q,source_reference=" "),)},
    {"questions":(replace(Q,status="unknown"),)},
])
def test_invalid_normalized_data_atomic(db_path,changes):
    before = state(db_path)
    with pytest.raises(ValueError):
        install_revision(db_path,replace(P,**changes),RAW)
    assert state(db_path)==before


def test_synthetic_radio_and_composite_isolation(db_path):
    install_revision(db_path,replace(P,source_kind="synthetic"),RAW,assignments=(ASE,))
    fake, = members(db_path,synthetic=True)
    assert members(db_path)==()
    install_revision(db_path,P,RAW,assignments=(ASE,))
    real, = members(db_path)
    assert fake!=real
    radio = select_questions(db_path,None,"T",synthetic=True,as_of=DAY,seed=1)
    assert len(radio)==10
    assert not {fake,real}.intersection(q.id for q in radio)
    with closing(database.connect(db_path)) as db:
        radio_source = db.execute("SELECT id FROM content_source WHERE radio_class='T' AND synthetic=1").fetchone()[0]
    assign_source(db_path,radio_source,ASE)
    assert set(members(db_path,synthetic=True))=={fake,*[q.id for q in radio]}
    assert members(db_path)==(real,)


def test_manifest_order_and_default_dates(db_path):
    other = replace(Q,source_question="another")
    src = replace(P,questions=(Q,other),effective_from=None,effective_to=None)
    pid = install_revision(db_path,src,RAW,assignments=(ASE,))
    assert install_revision(db_path,replace(src,questions=(other,Q)),RAW)==pid
    with closing(database.connect(db_path)) as db:
        dates = tuple(db.execute("SELECT effective_from,effective_to FROM pool WHERE id=?",(pid,)).fetchone())
    assert dates[1]=="9999-12-31"
    assert len(members(db_path,day=dates[0]))==2


def test_instruction_changes_require_review_and_preserve_history(db_path):
    install_revision(db_path,P,RAW,assignments=(ASE,))
    old, = members(db_path)
    save_revision(db_path,"Lesson","Explanation",[old],provenance="original",license="private")
    new = replace(Q,source_revision="2",wording="What is 1 + 3?")
    pid = install_revision(db_path,publication(questions=(new,)),b"next")
    new_id, = members(db_path,day=NEXT)
    pending = pending_reviews(db_path)
    assert len(pending)==1 and pending[0]["old_question_id"]==old
    assert pending[0]["new_question_id"]==new_id
    with closing(database.connect(db_path)) as db:
        assert [r[0] for r in db.execute("SELECT question_id FROM instructional_question")]==[old]
    key = pending[0]["revision_id"],old,pid
    with pytest.raises(ValueError):
        resolve_review(db_path,*key,target_question_id=old,reviewer="R",notes="Wrong revision")
    resolve_review(db_path,*key,target_question_id=new_id,reviewer="R",notes="Reviewed")
    assert pending_reviews(db_path)==[]
    with closing(database.connect(db_path)) as db:
        assert {r[0] for r in db.execute("SELECT question_id FROM instructional_question")}=={old,new_id}


def test_schema23_upgrade_preserves_populated_history(tmp_path,monkeypatch):
    from ham_lme.synthetic import seed
    path = tmp_path/"upgrade.db"
    migrations = database.MIGRATIONS[:24]
    monkeypatch.setattr(database,"MIGRATIONS",migrations)
    with monkeypatch.context() as patch:
        patch.setattr(database,"MIGRATIONS",migrations[:23])
        seed(path)
        questions = select_questions(path,2,"T",synthetic=True,as_of=DAY,seed=7)
        sid = create_session(path,questions,adaptive=True,name="Preserved")
        pos,shown = next_question(path,sid)
        label = next(l for l,c in zip("ABCD",shown.choices) if c[0]==shown.correct_choice)
        assert submit(path,sid,pos,label+"C",2.5).correct
        save_revision(path,"Lesson","Explanation",[shown.id],provenance="original",license="private")
        before = state(path)
    assert database.migrate(path)==[24]
    assert database.migrate(path)==[]
    assert state(path,before)==before
    backup, = tmp_path.glob("upgrade.db.schema-23-*.bak")
    assert state(backup)==before
    with closing(database.connect(path)) as db:
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    assert next_question(path,sid) is not None
    assert select_questions(path,2,"T",synthetic=True,as_of=DAY,seed=7)==questions
