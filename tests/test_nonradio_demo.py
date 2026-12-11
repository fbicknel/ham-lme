"""Run the packaged non-radio demonstration through actual public CLI workflows."""
from contextlib import closing
from importlib.resources import files
from hashlib import sha256
import json

import pytest

from ham_lme import cli
from ham_lme.answer_formats import ChoiceResponse
from ham_lme.csv_adapter import CSVMetadata
from ham_lme.coverage import scoped_coverage_report
from ham_lme.database import connect
from ham_lme.learning_context import read_context
from ham_lme.question_presentation import SessionChoice
from ham_lme.retention import history
from ham_lme.session import next_question, submit_choice, load_attempts, session_statistics, session_status
from ham_lme.session_scope import examination_scope
from ham_lme.config import Config

PROGRAM="demo-math"
SOURCE="demo:math"
ARITHMETIC=("math-add","math-even","math-zero")
PROPERTIES=("math-zero","math-prime")


def test_packaged_example_is_available_without_database(tmp_path,capsys):
    db=tmp_path/"not-created.db"
    cli.main(["--db",str(db),"admin","source","example"])
    raw=capsys.readouterr().out.encode()
    assert raw==files("ham_lme").joinpath("example-math.csv").read_bytes()
    assert not db.exists()
    source=CSVMetadata(SOURCE,"1",divisible=True)(raw,"example")
    assert {q.source_question for q in source.questions}==set(ARITHMETIC+PROPERTIES)
    assert {len(q.choices) for q in source.questions}=={2,3,4,5}
    assert {q.answer_kind for q in source.questions}=={"single-choice","multiple-selection"}


@pytest.fixture
def demo(sample_db,tmp_path,capsys):
    prefix=["--db",str(sample_db)]
    def command(*args):
        cli.main(prefix+list(args))
        return capsys.readouterr().out
    def admin(*args):
        return json.loads(command("admin",*args))
    document=tmp_path/"demo-math.csv"
    document.write_text(command("admin","source","example"),encoding="utf-8")
    admin("program","create",PROGRAM,"Demo Mathematics")
    admin("qualification","add",PROGRAM,"arithmetic","Arithmetic")
    admin("qualification","add",PROGRAM,"properties","Number properties")
    report=admin("source","stage-local",str(document),"--namespace",SOURCE,"--revision","1",
                 "--divisible","--effective-from","2020-01-01")
    assert report["population"]["active"]==4 and report["checksum"]==sha256(document.read_bytes()).hexdigest()
    assert not any(s["namespace"]==SOURCE for s in admin("source","list"))
    assert admin("source","review","csv")==report
    assert len(admin("source","commit","csv")["installed"])==1
    sid=next(s["id"] for s in admin("source","list") if s["namespace"]==SOURCE)
    admin("source","assign",str(sid),PROGRAM,"arithmetic",*[
        arg for q in ARITHMETIC for arg in ("--question",q)])
    admin("source","assign",str(sid),PROGRAM,"properties",*[
        arg for q in PROPERTIES for arg in ("--question",q)])
    command("program","select",PROGRAM)
    return sample_db,command,admin,sid


def coverage(path):
    return scoped_coverage_report(path,PROGRAM,("arithmetic","properties"))


def test_public_workflow_shared_population_and_evidence(demo,monkeypatch,tmp_path):
    path,command,admin,source_id=demo
    assert read_context(path).program_code==PROGRAM
    assert not read_context(path).multi_qualification
    initial=coverage(path)
    assert initial["population"]==4 and initial["answered"]==0
    assert initial["qualifications"]["arithmetic"]["population"]==3
    assert initial["qualifications"]["properties"]["population"]==2
    shared=next(q for q in initial["questions"] if q["official_id"]=="math-zero")
    assert set(shared["qualifications"])=={"arithmetic","properties"}
    launched=[]
    def run(path,sid,**options):
        launched.append(sid)
        while (pending:=next_question(path,sid)):
            position,q=pending
            assert isinstance(q,SessionChoice)
            response=ChoiceResponse(tuple(i for i,c in enumerate(q.choices,1) if c[0] in q.key.correct_ids))
            assert submit_choice(path,sid,position,response,"C",1).correct
    monkeypatch.setattr(cli,"run",run)
    monkeypatch.setattr(cli,"load_config",lambda:Config())
    command("exam","--qualifications","arithmetic","--questions","3","--adaptive","--seed","7","--instant")
    first=launched[-1]
    assert session_status(path,first)["completed"]
    assert {a.question.official_id for a in load_attempts(path,first)}==set(ARITHMETIC)
    after=coverage(path)
    assert after["answered"]==3
    assert after["qualifications"]["properties"]["answered"]==1
    with closing(connect(path)) as db:
        evidence=history(db,shared["revision_id"])
        assert len(evidence)==1 and evidence[0].qualifies
        assert db.execute("SELECT status FROM question_mastery WHERE question_id=?",
                          (shared["revision_id"],)).fetchone()[0]=="mastered"
    with pytest.raises(SystemExit) as error:
        command("exam","--qualifications","arithmetic,properties","--questions","4")
    assert error.value.code==2 and len(launched)==1
    admin("program","policy",PROGRAM,"multi")
    command("exam","--qualifications","arithmetic,properties","--questions","4","--seed","7","--instant")
    second=launched[-1]
    assert {a.question.official_id for a in load_attempts(path,second)}==set(ARITHMETIC+PROPERTIES)
    assert len(load_attempts(path,second))==4 and coverage(path)["answered"]==4
    stats=session_statistics(path,second)
    assert stats["overall"]["total"]==4
    assert stats["classes"]["arithmetic"]["total"]==3
    assert stats["classes"]["properties"]["total"]==2
    assert examination_scope(path,first)["qualifications"]==["arithmetic"]
    output=tmp_path/"demo-export.json"
    command("export",str(second),"--output",str(output))
    data=json.loads(output.read_text())
    assert data["version"]==2 and data["scope"]["program"]==PROGRAM
    assert len(data["questions"])==4
    assert all(q["attempt"]["correct"] and q["attempt"]["original_ids"] for q in data["questions"])
    command("program","select","amateur-radio")
    assert {row["id"] for row in json.loads(command("list","--program",PROGRAM,"--json"))}=={first,second}
    assert read_context(path).program_code=="amateur-radio"
    assert examination_scope(path,second)["program"]==PROGRAM
    assert len(admin("source","inspect",str(source_id))["qualification_assignments"])==2


@pytest.mark.parametrize("code,expected",[("arithmetic",ARITHMETIC),("properties",PROPERTIES)])
def test_demonstration_scope_matches_documented_membership(demo,code,expected):
    path,_,_,_=demo
    report=coverage(path)
    assert {r["official_id"] for r in report["questions"] if code in r["qualifications"]}==set(expected)
