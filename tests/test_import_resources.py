"""Resource bounds on amplified normalized text and malformed diagnostics."""
from dataclasses import replace
import csv
from io import StringIO

import pytest

from ham_lme import source_limits as limits, admin_acquisition as acquire
from ham_lme.csv_adapter import CSVMetadata, REQUIRED
from ham_lme.pool_ingest import ChoiceQuestionRecord, SourceRevision, install_revision

META=CSVMetadata("resource-fixture","1",effective_from="2020-01-01")


def raw_questions(count=1,text="日本語"*20):
    stream=StringIO(newline="")
    writer=csv.writer(stream)
    writer.writerow(REQUIRED)
    for i in range(count):
        for n in range(2):
            writer.writerow((f"q{i}","1",text,"single-choice",str(n),text,"true" if n==0 else "false"))
    return stream.getvalue().encode()


@pytest.mark.parametrize("bound,match",[("MAX_QUESTION_BYTES","question text byte limit"),
                                         ("MAX_NORMALIZED_BYTES","normalized text byte limit")])
def test_csv_aggregate_utf8_limit(sample_db,tmp_path,monkeypatch,bound,match):
    monkeypatch.setattr(limits,bound,400)
    doc=tmp_path/"large.csv"
    doc.write_bytes(raw_questions())
    before=sample_db.read_bytes()
    with pytest.raises(ValueError,match=match):
        acquire.stage_csv_local(sample_db,doc,META)
    assert not acquire.candidates(sample_db) and sample_db.read_bytes()==before


@pytest.mark.parametrize("bound,match",[("MAX_QUESTION_BYTES","text byte limit"),
                                         ("MAX_NORMALIZED_BYTES","normalized text byte limit")])
def test_normalized_adapter_aggregate_bound(sample_db,monkeypatch,bound,match):
    monkeypatch.setattr(limits,bound,400)
    q=ChoiceQuestionRecord("q","1","日"*100,(("yes","日"*100),("no","No")),
                          "single-choice",("yes",),"p1")
    before=sample_db.read_bytes()
    with pytest.raises(ValueError,match=match):
        install_revision(sample_db,SourceRevision("amplified","1","local",(q,)),b"tiny")
    assert sample_db.read_bytes()==before


def test_wide_header_diagnostic_bounded():
    raw=(",".join("column"+str(i) for i in range(20000))+"\n").encode()
    with pytest.raises(ValueError,match="Unexpected columns") as exc:
        META(raw,"fixture")
    assert len(str(exc.value))<2000 and "more" in str(exc.value)


def test_oversized_field_diagnostic_bounded():
    raw=raw_questions(text="x").replace(b",true",b","+b"x"*100000,1)
    with pytest.raises(ValueError,match="expected lowercase") as exc:
        META(raw,"fixture")
    assert len(str(exc.value))<1000


def test_incremental_decode_bom_crlf_and_multiline():
    raw=b"\xef\xbb\xbf"+raw_questions(text="Café\r\n日本語")
    q,=META(raw,"fixture").questions
    assert q.wording=="Café\r\n日本語" and q.choices[0][1]==q.wording


def test_invalid_utf8_later_in_document():
    raw=raw_questions(1000)+b"\xff"
    with pytest.raises(ValueError,match="Invalid UTF-8"):
        META(raw,"fixture")
