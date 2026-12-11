"""Generalized import security boundaries: no mutation on rejected input."""
from contextlib import closing
from dataclasses import replace
import csv
from io import StringIO
import os

import pytest

from ham_lme import admin_acquisition as acquire, source_limits as limits, source_stage
from ham_lme.csv_adapter import CSVMetadata, REQUIRED
from ham_lme.database import connect
from ham_lme.pool_ingest import ChoiceQuestionRecord, SourceRevision, install_revision

META=CSVMetadata("bounded","1",effective_from="2020-01-01")
FIELDS=(*REQUIRED,"source_reference")


def document_bytes(*,field=None,value=None):
    rows=[
        dict(zip(FIELDS,("q1","1","Question?","single-choice","yes","Yes","true","p1"))),
        dict(zip(FIELDS,("q1","1","Question?","single-choice","no","No","false","p1"))),
    ]
    if field:
        rows[0][field]=value
        if field not in ("choice_id","choice_text"):
            rows[1][field]=value
    stream=StringIO(newline="")
    writer=csv.DictWriter(stream,fieldnames=FIELDS)
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()


def rejected(path,tmp_path,raw,match,metadata=META):
    doc=tmp_path/"untrusted.csv"
    doc.write_bytes(raw)
    before=path.read_bytes()
    with pytest.raises(ValueError,match=match):
        acquire.stage_csv_local(path,doc,metadata)
    assert not acquire.candidates(path) and path.read_bytes()==before


@pytest.mark.parametrize("field",["question_id","question_revision","choice_id","wording","choice_text","source_reference"])
@pytest.mark.parametrize("control",["\x1b[2J","\u202e","\x7f"])
def test_untrusted_controls_rejected_before_staging(sample_db,tmp_path,field,control):
    rejected(sample_db,tmp_path,document_bytes(field=field,value="before"+control+"after"),
             "prohibited control or formatting character")


@pytest.mark.parametrize("field",["namespace","revision"])
def test_metadata_controls_rejected(sample_db,tmp_path,field):
    meta=replace(META,**{field:"bad\x1b[2J"})
    rejected(sample_db,tmp_path,document_bytes(),"prohibited control",meta)


@pytest.mark.parametrize("field",["question_id","question_revision","choice_id"])
def test_embedded_identity_newline_rejected(sample_db,tmp_path,field):
    rejected(sample_db,tmp_path,document_bytes(field=field,value="one\ntwo"),"prohibited control")


def test_human_text_roundtrips_without_normalization(sample_db,tmp_path):
    value=" Café, 日本語\r\nsecond\tline\u200d "
    raw=document_bytes(field="wording",value=value)
    doc=tmp_path/"legitimate.csv"
    doc.write_bytes(raw)
    q,=META(raw,doc.as_uri()).questions
    assert q.wording==value
    acquire.stage_csv_local(sample_db,doc,META)
    acquire.commit(sample_db,"csv")
    with closing(connect(sample_db)) as db:
        assert db.execute("SELECT wording FROM question WHERE wording=?",(value,)).fetchone()[0]==value


@pytest.mark.parametrize("constant,bound,match",[
    ("MAX_ROWS",1,"record count limit"),
    ("MAX_CHOICES",1,"choice count limit"),
    ("MAX_PHYSICAL_LINE",10,"physical line limit"),
    ("MAX_PHYSICAL_LINES",2,"physical line limit"),
    ("MAX_ID_CHARS",1,"character limit"),
    ("MAX_TEXT_CHARS",4,"character limit"),
    ("MAX_SOURCE_BYTES",10,"oversized CSV"),
])
def test_parser_limits_atomic(sample_db,tmp_path,monkeypatch,constant,bound,match):
    monkeypatch.setattr(limits,constant,bound)
    rejected(sample_db,tmp_path,document_bytes(),match)


def test_question_count_bound(sample_db,tmp_path,monkeypatch):
    monkeypatch.setattr(limits,"MAX_QUESTIONS",1)
    raw=document_bytes()
    tail=raw.split(b"\r\n",1)[1].replace(b"q1,",b"q2,")
    rejected(sample_db,tmp_path,raw+tail,"question count limit")


@pytest.mark.parametrize("kind",["directory","fifo","db-hardlink"])
def test_local_special_or_database_alias_rejected(sample_db,tmp_path,kind):
    doc=tmp_path/"input.csv"
    if kind=="directory":
        doc.mkdir()
    elif kind=="fifo":
        os.mkfifo(doc)
    else:
        os.link(sample_db,doc)
    before=sample_db.read_bytes()
    with pytest.raises(ValueError,match="regular file|database or candidate"):
        acquire.stage_csv_local(sample_db,doc,META)
    assert not acquire.candidates(sample_db) and sample_db.read_bytes()==before


def test_generic_local_adapter_never_reads_fifo(sample_db,tmp_path):
    doc=tmp_path/"pipe"
    os.mkfifo(doc)
    with pytest.raises(ValueError,match="regular file"):
        source_stage.stage_local(sample_db,tmp_path/"candidate.json",doc,
                                 lambda *a:pytest.fail("adapter called"))


def test_normalized_installer_rejects_unsafe_choice_id(sample_db):
    q=ChoiceQuestionRecord("q1","1","Question?",(("a\x1b","Yes"),("b","No")),
                          "single-choice",("a\x1b",),"p1")
    source=SourceRevision("bounded","1","fixture",(q,),effective_from="2020-01-01")
    before=sample_db.read_bytes()
    with pytest.raises(ValueError,match="prohibited control"):
        install_revision(sample_db,source,b"fixture")
    assert sample_db.read_bytes()==before
