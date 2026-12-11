"""Typed source content preserves real identities, provenance and display order."""
from contextlib import closing
from dataclasses import replace
import json
import sqlite3

import pytest

from ham_lme import database, source_stage
from ham_lme.answer_formats import ChoiceResponse, SINGLE_CHOICE, MULTIPLE_SELECTION
from ham_lme.catalog import eligible_question_ids
from ham_lme.engine import select_questions
from ham_lme.pool_ingest import Assignment, ChoiceQuestionRecord, QuestionRecord, SourceRevision, install_revision
from ham_lme.question_presentation import ChoicePresentation, read_presentation
from ham_lme.scoped_learning import create_scoped_session
from ham_lme.session import create_session, next_question, submit, list_sessions
from ham_lme.synthetic import seed

DAY="2026-12-10"
TRUE=ChoiceQuestionRecord("truth","1","True?",(("true","True"),("false","False")),
                          SINGLE_CHOICE,("true",),"page 1",True)
MULTI=ChoiceQuestionRecord("multi","1","Select all",(("one","One"),("two","Two"),
    ("three","Three"),("four","Four"),("five","Five")),MULTIPLE_SELECTION,
    ("five","two"),"page 2",True)
LEGACY=QuestionRecord("legacy","1","Legacy?",tuple((c,c) for c in "ABCD"),"A","page 3")
SOURCE=SourceRevision("typed-fixture","1","fixture",(TRUE,MULTI,LEGACY),
                      effective_from="2026-01-01",effective_to="2026-12-31")
ASSIGN=Assignment("amateur-radio","T")


def ids(path,pid):
    with closing(database.connect(path)) as db:
        return dict(db.execute("""SELECT r.source_question,r.question_id
            FROM source_revision_member m JOIN source_question_revision r
            ON r.question_id=m.question_id WHERE m.pool_id=?""",(pid,)))


def state(path,tables=None):
    with closing(database.connect(path)) as db:
        if tables is None:
            tables=[r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        return {t:[tuple(r) for r in db.execute('SELECT * FROM "'+t+'" ORDER BY rowid')] for t in tables}


def test_mixed_install_no_placeholder_choices(sample_db):
    pid=install_revision(sample_db,SOURCE,b"original",assignments=(ASSIGN,))
    q=ids(sample_db,pid)
    with closing(database.connect(sample_db)) as db:
        assert set(eligible_question_ids(db,"amateur-radio",("T",),as_of=DAY))==set(q.values())
        for name in ("truth","multi"):
            assert db.execute("SELECT correct_choice FROM question WHERE id=?",(q[name],)).fetchone()[0] is None
            assert not db.execute("SELECT * FROM choice WHERE question_id=?",(q[name],)).fetchall()
        assert db.execute("SELECT count(*) FROM typed_question_content").fetchone()[0]==2
        assert db.execute("SELECT count(*) FROM choice WHERE question_id=?",(q["legacy"],)).fetchone()[0]==4
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    assert read_presentation(sample_db,q["truth"]).key.correct_ids==("true",)
    assert read_presentation(sample_db,q["multi"]).key.kind==MULTIPLE_SELECTION
    assert read_presentation(sample_db,q["legacy"]).key.correct_ids==("A",)


def test_staged_typed_roundtrip_and_legacy_shape(sample_db,tmp_path):
    candidate=tmp_path/"candidate.json"
    before=state(sample_db)
    report=source_stage.stage(sample_db,candidate,SOURCE,b"original",assignments=(ASSIGN,))
    assert state(sample_db)==before and report==source_stage.review(candidate)
    raw=json.loads(candidate.read_text())["payload"]["source"]["questions"]
    assert raw[0]["correct_ids"]==["true"] and "correct_choice" not in raw[0]
    assert raw[2]["correct_choice"]=="A" and "answer_kind" not in raw[2]
    pid=source_stage.commit(sample_db,candidate)
    assert read_presentation(sample_db,ids(sample_db,pid)["multi"]).key.correct_ids==("five","two")


def test_idempotence_order_independent_correct_set(sample_db):
    pid=install_revision(sample_db,SOURCE,b"original")
    reordered=replace(SOURCE,questions=(LEGACY,replace(MULTI,correct_ids=("two","five")),TRUE))
    assert install_revision(sample_db,reordered,b"original")==pid
    new=replace(reordered,revision="2",effective_from="2026-06-01")
    assert ids(sample_db,install_revision(sample_db,new,b"new"))==ids(sample_db,pid)


@pytest.mark.parametrize("change", [
    {"correct_ids":("one","two")}, {"answer_kind":SINGLE_CHOICE,"correct_ids":("two",)},
    {"choices":tuple(reversed(MULTI.choices))}, {"wording":"Changed"},
    {"shuffle_safe":False},
])
def test_changed_content_requires_new_revision(sample_db,change):
    install_revision(sample_db,SOURCE,b"original")
    before=state(sample_db)
    modified=replace(SOURCE,revision="2",effective_from="2026-06-01",
                     questions=(TRUE,replace(MULTI,**change),LEGACY))
    with pytest.raises(ValueError,match="Conflicting source question revision"):
        install_revision(sample_db,modified,b"new")
    assert state(sample_db)==before


@pytest.mark.parametrize("change", [
    {"correct_ids":("missing",)}, {"correct_ids":("two","two")},
    {"correct_ids":()}, {"answer_kind":"numeric"}, {"choices":(("two","Two"),)},
    {"choices":(("two","Two"),("two","Duplicate"),("five","Five"))},
    {"choices":(("two",""),("five","Five"))}, {"shuffle_safe":1},
])
def test_invalid_typed_import_atomic(sample_db,change):
    before=state(sample_db)
    with pytest.raises(ValueError):
        install_revision(sample_db,replace(SOURCE,questions=(replace(MULTI,**change),)),b"invalid")
    assert state(sample_db)==before


def test_frozen_presentation_and_correctness_after_revision(sample_db):
    first=install_revision(sample_db,SOURCE,b"original")
    qid=ids(sample_db,first)["multi"]
    shown=read_presentation(sample_db,qid,shuffle_answers=True,seed=7)
    frozen=shown.encode()
    positions=tuple(i for i,(c,_) in enumerate(shown.choices,1) if c in shown.key.correct_ids)
    assert shown.evaluate(ChoiceResponse(positions)).correct
    assert shown.evaluate_learning(ChoiceResponse(positions),"G").confidence=="G"
    assert not shown.evaluate(ChoiceResponse((positions[0],))).correct
    revised=replace(MULTI,source_revision="2",correct_ids=("one",))
    second=install_revision(sample_db,replace(SOURCE,revision="2",effective_from="2026-06-01",
                        questions=(TRUE,revised,LEGACY)),b"new")
    new=ids(sample_db,second)["multi"]
    assert new!=qid and read_presentation(sample_db,new).key.correct_ids==("one",)
    assert ChoicePresentation.decode(frozen)==shown
    assert ChoicePresentation.decode(frozen).evaluate(ChoiceResponse(positions)).correct
    assert read_presentation(sample_db,qid).key.correct_ids==shown.key.correct_ids


def test_legacy_presentation_adapter(sample_db):
    q=select_questions(sample_db,1,"T",synthetic=True,as_of=DAY,shuffle_answers=False)[0]
    shown=read_presentation(sample_db,q.id)
    assert shown.choices==q.choices and shown.key.correct_ids==(q.correct_choice,)
    assert ChoicePresentation.decode(shown.encode())==shown


def test_typed_content_is_immutable_and_legacy_submission_fails_closed(sample_db):
    pid=install_revision(sample_db,SOURCE,b"original",assignments=(ASSIGN,))
    qid=ids(sample_db,pid)["multi"]
    with closing(database.connect(sample_db)) as db, db:
        for sql,args in (
            ("UPDATE typed_question_content SET correct_ids='[]' WHERE question_id=?",(qid,)),
            ("DELETE FROM typed_question_content WHERE question_id=?",(qid,)),
            ("UPDATE question SET wording='Changed' WHERE id=?",(qid,)),
            ("INSERT INTO choice VALUES (?,'A','Placeholder')",(qid,)),
        ):
            with pytest.raises(sqlite3.IntegrityError):
                db.execute(sql,args)
    from ham_lme.question_presentation import SessionChoice
    sid=create_scoped_session(sample_db,None,("T",),as_of=DAY,shuffle_questions=False)
    pos,question=next_question(sample_db,sid)
    assert isinstance(question,SessionChoice)
    with pytest.raises(ValueError,match="requires submit_choice"):
        submit(sample_db,sid,pos,"AC",1.0)
    assert next_question(sample_db,sid)==(pos,question)


def test_schema26_upgrade_retains_exact_existing_rows(tmp_path,monkeypatch):
    path=tmp_path/"old.db"
    monkeypatch.setattr(database,"MIGRATIONS",database.MIGRATIONS[:27])
    with monkeypatch.context() as patch:
        patch.setattr(database,"MIGRATIONS",database.MIGRATIONS[:26])
        seed(path)
        pid=install_revision(path,replace(SOURCE,questions=(LEGACY,)),b"legacy",assignments=(ASSIGN,))
        sid=create_session(path,select_questions(path,2,"T",synthetic=True,as_of=DAY,seed=7),adaptive=True)
        pos,q=next_question(path,sid)
        display=next(l for l,c in zip("ABCD",q.choices) if c[0]==q.correct_choice)
        assert submit(path,sid,pos,display+"C",1.0).correct
        before=state(path)
    assert database.migrate(path)==[27]
    assert database.migrate(path)==[]
    assert state(path,before)==before
    backup,=tmp_path.glob("old.db.schema-26-*.bak")
    assert state(backup)==before
    with closing(database.connect(path)) as db:
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    assert next_question(path,sid) is not None
    assert install_revision(path,replace(SOURCE,questions=(LEGACY,)),b"legacy",assignments=(ASSIGN,))==pid
    assert read_presentation(path,ids(path,pid)["legacy"]).key.correct_ids==("A",)
