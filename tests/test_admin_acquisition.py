"""Administrative source acquisition, explicit review, and exact staged content."""
from contextlib import closing
from dataclasses import replace
from hashlib import sha256
from io import BytesIO
import json
from zipfile import ZipFile

import pytest

from ham_lme import admin_acquisition as acquire, admin_menu, cli, pool_stage, source_registry
from ham_lme import catalog_admin, program_scope
from ham_lme.csv_adapter import CSVMetadata
from ham_lme.database import connect
from ham_lme.pool_ingest import Assignment, assign_source
from ham_lme.question_presentation import read_presentation
from ham_lme.scoped_learning import create_scoped_session
from ham_lme.session import next_question, submit_choice, load_attempts
from ham_lme.answer_formats import ChoiceResponse

HEADER="question_id,question_revision,wording,answer_kind,choice_id,choice_text,correct"
ROWS=[
    "q1,1,True?,single-choice,yes,Yes,true",
    "q1,1,True?,single-choice,no,No,false",
    "q2,1,Select all,multiple-selection,a,One,true",
    "q2,1,Select all,multiple-selection,b,Two,false",
    "q2,1,Select all,multiple-selection,c,Three,true",
]
RAW=("\n".join([HEADER,*ROWS])+"\n").encode()
META=CSVMetadata("fixture-csv","1",divisible=True,effective_from="2020-01-01")
DAY="2026-12-10"


@pytest.fixture
def document(tmp_path):
    p=tmp_path/"questions.csv"
    p.write_bytes(RAW)
    return p


def installed(path):
    return [s for s in catalog_admin.sources(path) if s["namespace"]==META.namespace]


def test_local_stage_review_commit_nonradio_learning(sample_db,document):
    program_scope.create_program(sample_db,"math","Mathematics",(("base","Basics"),))
    before=sample_db.read_bytes()
    report=acquire.stage_csv_local(sample_db,document,META,assignments=(Assignment("math","base"),))
    assert sample_db.read_bytes()==before
    assert not installed(sample_db)
    assert report["checksum"]==sha256(RAW).hexdigest()
    assert report["source"]==document.resolve().as_uri()
    assert report["population"]["active"]==2 and report["divisible"]
    assert acquire.candidates(sample_db)=={"csv":str(acquire.candidate_path(sample_db,"csv"))}
    reviewed,digest=acquire.reviewed(sample_db,"csv")
    assert reviewed==report
    # Source file can change or disappear after staging; install the reviewed bytes.
    document.unlink()
    result=acquire.commit(sample_db,"csv",expected=digest)
    assert len(result["installed"])==1 and not acquire.candidates(sample_db)
    sid=create_scoped_session(sample_db,None,("base",),program_code="math",as_of=DAY,seed=7)
    while (pending:=next_question(sample_db,sid)):
        pos,q=pending
        response=ChoiceResponse(tuple(i for i,c in enumerate(q.choices,1) if c[0] in q.key.correct_ids))
        assert submit_choice(sample_db,sid,pos,response,"C",1).correct
    assert {a.question.key.kind for a in load_attempts(sample_db,sid)}=={"single-choice","multiple-selection"}


@pytest.mark.parametrize("raw",[
    b"", b"\xff", b"wrong,header\n1,2", (HEADER+",correct\n"+ROWS[0]+"\n").encode(),
    (HEADER+"\n"+ROWS[0]+",extra\n").encode(),
    (HEADER+"\n"+ROWS[0]+"\n").encode(),
    (HEADER+"\n"+ROWS[0]+"\n"+ROWS[1].replace("True?","Different?")+"\n").encode(),
    (HEADER+"\n"+ROWS[0]+"\n"+ROWS[1].replace("false","maybe")+"\n").encode(),
    (HEADER+"\n"+ROWS[0]+"\n"+ROWS[0]+"\n").encode(),
    (HEADER+"\n"+ROWS[0].replace("true","false")+"\n"+ROWS[1]+"\n").encode(),
])
def test_invalid_csv_never_installs_or_stages(sample_db,document,raw):
    document.write_bytes(raw)
    before=sample_db.read_bytes()
    with pytest.raises(ValueError):
        acquire.stage_csv_local(sample_db,document,META)
    assert sample_db.read_bytes()==before and not acquire.candidates(sample_db)


def test_optional_fields_and_order():
    raw=(HEADER+",source_reference,shuffle_safe,status\n"+
         ROWS[0]+",page 7,true,deprecated\n"+
         ROWS[1]+",page 7,true,deprecated\n").encode()
    q,=META(raw,"file:///fixture").questions
    assert q.choices==(("yes","Yes"),("no","No"))
    assert q.correct_ids==("yes",) and q.shuffle_safe and q.status=="deprecated"
    assert q.source_reference=="page 7"


def test_remote_csv_provenance(sample_db):
    class Response(BytesIO):
        def geturl(self): return "https://example.org/final.csv"
    def opener(request,*,timeout):
        assert request.full_url=="https://example.org/initial.csv" and timeout==60
        return Response(RAW)
    report=acquire.stage_csv_remote(sample_db,"https://example.org/initial.csv",META,opener=opener)
    assert report["source"]=="https://example.org/final.csv"
    assert report["checksum"]==sha256(RAW).hexdigest() and not installed(sample_db)
    acquire.commit(sample_db,"csv")
    details=catalog_admin.source_details(sample_db,installed(sample_db)[0]["id"],as_of=DAY)
    assert details["current_publication"]["source"]==report["source"]


def test_pending_candidate_never_replaced_or_refetched(sample_db,document):
    acquire.stage_csv_local(sample_db,document,META)
    candidate=acquire.candidate_path(sample_db,"csv")
    before=candidate.read_bytes()
    with pytest.raises(FileExistsError):
        acquire.stage_csv_local(sample_db,document,replace(META,revision="2"))
    with pytest.raises(FileExistsError):
        acquire.stage_csv_remote(sample_db,"https://example.org/new",META,
            opener=lambda *a,**kw:pytest.fail("network access"))
    assert candidate.read_bytes()==before
    acquire.discard(sample_db,"csv")
    assert not acquire.candidates(sample_db) and not installed(sample_db)


def test_stale_baseline_retains_candidate(sample_db,document):
    acquire.stage_csv_local(sample_db,document,META)
    program_scope.create_program(sample_db,"other","Other")
    with pytest.raises(ValueError,match="baseline changed"):
        acquire.commit(sample_db,"csv")
    assert "csv" in acquire.candidates(sample_db) and not installed(sample_db)


@pytest.mark.parametrize("operation",["commit","discard"])
def test_changed_candidate_after_review_refused(sample_db,document,operation):
    acquire.stage_csv_local(sample_db,document,META)
    _,digest=acquire.reviewed(sample_db,"csv")
    candidate=acquire.candidate_path(sample_db,"csv")
    candidate.write_bytes(candidate.read_bytes()+b"\n")
    with pytest.raises(ValueError,match="changed since review"):
        getattr(acquire,operation)(sample_db,"csv",expected=digest)
    assert candidate.exists() and not installed(sample_db)


def test_candidate_symlink_and_hardlink_rejected(sample_db):
    candidate=acquire.candidate_path(sample_db,"csv")
    candidate.symlink_to(sample_db)
    with pytest.raises(ValueError,match="Unsafe candidate"):
        acquire.candidates(sample_db)
    candidate.unlink()
    candidate.hardlink_to(sample_db)
    try:
        with pytest.raises(ValueError,match="Unsafe candidate"):
            acquire.candidates(sample_db)
    finally:
        candidate.unlink()


def radio_document(path):
    paragraphs=["FCC Element 2 Question Pool","T1A Group","T1A01 (A)",
                "Question?","A. One","B. Two","C. Three","D. Four",
                "~~","~~~end of question pool text~~~"]
    xml='<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
    xml+=''.join(f'<w:p><w:r><w:t>{p}</w:t></w:r></w:p>' for p in paragraphs)
    with ZipFile(path,"w") as z:
        z.writestr("word/document.xml",xml+"</w:body></w:document>")
    return path


def stage_radio(path,tmp_path):
    doc=radio_document(tmp_path/"radio.docx")
    metadata=dict(revision="r1",effective_from="2026-07-01",effective_to="2030-06-30",source="fixture")
    return pool_stage.stage(path,acquire.candidate_path(path,"ncvec"),[(doc,metadata)])


def test_ncvec_and_csv_candidates_independent(sample_db,document,tmp_path,monkeypatch):
    expected=stage_radio(sample_db,tmp_path)
    monkeypatch.setattr(source_registry,"stage_known",lambda *a,**kw:pytest.fail("overwrote NCVEC candidate"))
    with pytest.raises(FileExistsError):
        acquire.stage_known(sample_db,"ncvec:T",force=True)
    acquire.stage_csv_local(sample_db,document,META)
    assert set(acquire.candidates(sample_db))=={"csv","ncvec"}
    assert acquire.review(sample_db,"ncvec")==expected
    acquire.discard(sample_db,"csv")
    assert len(acquire.commit(sample_db,"ncvec")["installed"])==1
    assert not acquire.candidates(sample_db)


def test_known_source_dispatch(sample_db,tmp_path,monkeypatch):
    calls=[]
    monkeypatch.setattr(source_registry,"stage_known",lambda *a,**kw:calls.append((a,kw)) or {"entries":[]})
    acquire.stage_known(sample_db,"ncvec:G",cache=tmp_path,force=True)
    assert calls==[((sample_db,acquire.candidate_path(sample_db,"ncvec"),tmp_path,"ncvec:G"),{"force":True})]
    assert {s["namespace"] for s in acquire.known_sources()}=={"ncvec:T","ncvec:G","ncvec:E"}


@pytest.mark.parametrize("field",["document","active","license_class"])
def test_ncvec_modified_report_rejected(sample_db,tmp_path,field):
    stage_radio(sample_db,tmp_path)
    candidate=acquire.candidate_path(sample_db,"ncvec")
    payload=json.loads(candidate.read_text())
    payload["entries"][0][field]={"document":"YQ==","active":2,"license_class":"G"}[field]
    candidate.write_text(json.dumps(payload))
    with pytest.raises(ValueError,match="checksum mismatch|review changed"):
        acquire.commit(sample_db,"ncvec")
    assert candidate.exists()


@pytest.mark.parametrize("action,confirmation",[
    ("admin-review-candidate",None),("admin-commit-candidate","cancel"),
    ("admin-commit-candidate","confirm"),("admin-discard-candidate","confirm")])
def test_menu_review_and_explicit_confirmation(sample_db,document,monkeypatch,action,confirmation):
    acquire.stage_csv_local(sample_db,document,META)
    seen=[]
    answers=iter(["csv",confirmation,"back"])
    def choose(screen,title,items,**kw):
        seen.append((title,kw))
        return next(answers)
    monkeypatch.setattr(admin_menu,"choose",choose)
    reviews=[]
    def view(screen,title,pages,**kwargs):
        reviews.append((title,pages,kwargs))
        return confirmation is not None
    monkeypatch.setattr(admin_menu,"view",view)
    admin_menu.execute(None,sample_db,action)
    assert reviews[0][0]=="Staged candidate review"
    assert any(META.namespace in line for line in reviews[0][1][0][2])
    if confirmation is not None:
        assert seen[1][1]["initial_key"]=="cancel"
    committed=action=="admin-commit-candidate" and confirmation=="confirm"
    removed=confirmation=="confirm"
    assert bool(installed(sample_db))==committed
    assert bool(acquire.candidates(sample_db))!=removed


def test_cli_source_acquisition_roundtrip(sample_db,document,capsys):
    prefix=["--db",str(sample_db),"admin","source"]
    def command(*args):
        cli.main(prefix+list(args))
        return json.loads(capsys.readouterr().out)
    report=command("stage-local",str(document),"--namespace",META.namespace,
        "--revision","1","--divisible","--effective-from","2020-01-01")
    assert command("review","csv")==report
    assert "csv" in command("candidates")
    assert not installed(sample_db)
    assert len(command("commit","csv")["installed"])==1
    assert command("candidates")=={}
    assert installed(sample_db)
