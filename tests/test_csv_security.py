"""Adversarial CSV-to-SQL regressions, using disposable databases only."""
from collections import Counter
from contextlib import closing
import csv
from hashlib import sha256
from io import StringIO

import pytest

from ham_lme import admin_acquisition as acquire
from ham_lme.csv_adapter import CSVMetadata, REQUIRED
from ham_lme.database import connect
from ham_lme.engine import select_questions
from ham_lme.pool_ingest import Assignment, assign_source
from ham_lme.program_scope import create_program
from ham_lme.question_presentation import read_presentation
from ham_lme.session import create_session, next_question, submit, load_attempts
from ham_lme.catalog import eligible_question_ids

DAY = "2026-12-10"
# SQL-like text must remain literal, even where an identifier is expected.
VALUE = """O'Reilly"); DELETE FROM attempt; -- /* literal */"""
FIELDS = (*REQUIRED, "source_reference")


def _state(path):
    with closing(connect(path)) as db:
        schema = [tuple(r) for r in db.execute(
            "SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name")]
        # Only names obtained from SQLite's schema; quote identifiers defensively.
        rows = {name: Counter(tuple(r) for r in db.execute(
            'SELECT * FROM "' + name.replace('"','""') + '"'))
            for kind,name,_,_ in schema if kind=="table"}
        return schema,rows


@pytest.mark.parametrize("field",[
    "question_id","question_revision","wording","choice_id","choice_text",
    "source_reference","namespace","publication_revision",
])
def test_csv_sql_like_values_are_literal(sample_db,tmp_path,field):
    create_program(sample_db,"security-fixture","Security fixture",(("basic","Basic"),))
    # Pre-existing learner history is a nonempty integrity sentinel.
    existing=create_session(sample_db,select_questions(sample_db,1,"T",
        synthetic=True,as_of=DAY,seed=7))
    pos,q=next_question(sample_db,existing)
    displayed=next(l for l,c in zip("ABCD",q.choices) if c[0]==q.correct_choice)
    assert submit(sample_db,existing,pos,displayed+"C",1.0).correct
    attempts=load_attempts(sample_db,existing)

    records=[
        dict(zip(FIELDS,("q1","1","Question?", "single-choice","yes","Yes","true","page 1"))),
        dict(zip(FIELDS,("q1","1","Question?", "single-choice","no","No","false","page 1"))),
    ]
    if field in FIELDS:
        records[0][field]=VALUE
        if field not in ("choice_id","choice_text"):
            records[1][field]=VALUE
    meta=CSVMetadata(VALUE if field=="namespace" else "security-fixture",
        VALUE if field=="publication_revision" else "1",divisible=True,effective_from="2020-01-01")
    buffer=StringIO(newline="")
    writer=csv.DictWriter(buffer,fieldnames=FIELDS)
    writer.writeheader()
    writer.writerows(records)
    raw=buffer.getvalue().encode()
    document=tmp_path/"untrusted.csv"
    document.write_bytes(raw)
    expected,=meta(raw,document.resolve().as_uri()).questions

    before=_state(sample_db)
    report=acquire.stage_csv_local(sample_db,document,meta)
    assert report["checksum"]==sha256(raw).hexdigest()
    assert report["added"]==[expected.source_question]
    assert _state(sample_db)==before
    saved,digest=acquire.reviewed(sample_db,"csv")
    assert saved==report
    pool_id,=acquire.commit(sample_db,"csv",expected=digest)["installed"]
    with closing(connect(sample_db)) as db:
        pool=db.execute("SELECT source_id,revision FROM pool WHERE id=?",(pool_id,)).fetchone()
        assert pool["revision"]==meta.revision
        source_id=pool["source_id"]
        assert db.execute("SELECT namespace FROM content_source WHERE id=?",
                          (source_id,)).fetchone()[0]==meta.namespace
        row=db.execute("""SELECT r.question_id,r.source_revision,m.source_reference,p.citation
            FROM source_question_revision r JOIN question_provenance p ON p.question_id=r.question_id
            JOIN source_revision_member m ON m.question_id=r.question_id
            WHERE r.source_id=? AND r.source_question=?""",
            (source_id,expected.source_question)).fetchone()
        assert row["source_revision"]==expected.source_revision
        assert row["source_reference"]==expected.source_reference
        assert row["citation"]==expected.source_reference
        qid=row["question_id"]
    assign_source(sample_db,source_id,Assignment("security-fixture","basic",(expected.source_question,)))
    presentation=read_presentation(sample_db,qid)
    assert presentation.official_id==expected.source_question
    assert presentation.wording==expected.wording
    assert presentation.choices==expected.choices
    assert presentation.key.correct_ids==expected.correct_ids
    with closing(connect(sample_db)) as db:
        assert eligible_question_ids(db,"security-fixture",("basic",),as_of=DAY)==(qid,)
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    assert load_attempts(sample_db,existing)==attempts
    schema,after=_state(sample_db)
    assert schema==before[0]
    changed={"content_source","pool","generalized_pool_provenance","question",
             "typed_question_content","source_question","source_question_revision",
             "question_provenance","source_revision_member","qualification_source",
             "qualification_source_question"}
    for table,rows in before[1].items():
        assert not rows-after[table],table
        if table not in changed:
            assert rows==after[table],table


def test_sql_like_header_rejected_without_database_changes(sample_db,tmp_path):
    document=tmp_path/"header.csv"
    document.write_text(",".join(REQUIRED[:-1])+',"correct; DELETE FROM question; --"\n')
    before=_state(sample_db)
    with pytest.raises(ValueError,match="Unexpected columns"):
        acquire.stage_csv_local(sample_db,document,CSVMetadata("security-fixture","1"))
    assert _state(sample_db)==before
    assert not acquire.candidates(sample_db)
