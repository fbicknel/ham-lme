"""CSV diagnostics and incidental padding must not change question identity."""
from hashlib import sha256
import pytest
from ham_lme.csv_adapter import CSVMetadata, REQUIRED
from ham_lme.csv_import_menu import EXAMPLE
from ham_lme import admin_acquisition as acquire

META=CSVMetadata("padding-demo","1",effective_from="2020-01-01")
HEADER=",".join(REQUIRED)


def test_padded_help_example_imports_and_preserves_original_bytes(sample_db,tmp_path):
    # Copying from a framed terminal can append the frame's fill spaces.
    raw=("\n".join(line.ljust(132) for line in EXAMPLE.splitlines())+"\n").encode()
    document=tmp_path/"padded.csv"
    document.write_bytes(raw)
    assert META(raw,"fixture").questions==META(EXAMPLE.encode(),"fixture").questions
    report=acquire.stage_csv_local(sample_db,document,META)
    assert report["population"]["active"]==2
    assert report["checksum"]==sha256(raw).hexdigest()
    assert len(acquire.commit(sample_db,"csv")["installed"])==1


def test_only_control_fields_are_trimmed():
    raw=(" "+HEADER.replace(",", " ,\t")+",shuffle_safe,status\n"
         "q1,1, Wording , single-choice ,yes, Yes , true , true , active \n"
         "q1,1, Wording , single-choice ,no, No , false , true , active \n").encode()
    q,=META(raw,"fixture").questions
    assert q.wording==" Wording "
    assert q.choices==(("yes"," Yes "),("no"," No "))
    assert q.correct_ids==("yes",) and q.shuffle_safe


@pytest.mark.parametrize("header,fragments",[
    (HEADER.replace("correct","correctness"),("Missing required columns: correct","Unexpected columns: 'correctness'")),
    (HEADER+", correct ",("Duplicate columns: 'correct'",)),
    (HEADER.replace(",",";"),("Use commas as the field delimiter",)),
    (HEADER.replace(",","\t"),("Use commas as the field delimiter",)),
    ("",("CSV header is missing",)),
])
def test_header_diagnostics(header,fragments):
    with pytest.raises(ValueError) as exc:
        META((header+"\n" if header else "").encode(),"fixture")
    assert all(f in str(exc.value) for f in fragments)


@pytest.mark.parametrize("row,fragments",[
    ("q1,1,True?,single-choice,yes,Yes,TRUE",("line 2","question 'q1'","Column correct","'TRUE'")),
    ("q1,1,True?,single-choice,yes,Yes",("line 2","expected 7 columns, found 6")),
    ("q1,1,True?,single-choice,yes,Yes,true,extra",("line 2","expected 7 columns, found 8")),
    ('q1,1,"unterminated',("Invalid CSV syntax near line 2",)),
    (" q1,1,True?,single-choice,yes,Yes,true\n q1,1,True?,single-choice,no,No,false",("question ' q1'","Invalid source_question")),
    ("q1,1,True?,single-choice,yes,Yes,true\nq1,1,Changed?,single-choice,no,No,false",("line 3","inconsistent metadata in wording")),
    ("q1,1,True?,single-choice,yes,Yes,true",("question 'q1'","line 2")),
])
def test_row_diagnostics(row,fragments):
    with pytest.raises(ValueError) as exc:
        META((HEADER+"\n"+row+"\n").encode(),"fixture")
    assert all(f in str(exc.value) for f in fragments)


def test_header_without_questions():
    with pytest.raises(ValueError,match="no question rows"):
        META((HEADER+"\n").encode(),"fixture")


def test_multiline_record_reports_physical_line():
    raw=(HEADER+'\nq1,1,"First\nSecond",single-choice,yes,Yes,maybe\n').encode()
    with pytest.raises(ValueError,match="CSV line 3, question 'q1'"):
        META(raw,"fixture")
