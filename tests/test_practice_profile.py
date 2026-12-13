"""Source-constrained Practice profiles, provenance and fail-closed quotas."""
from contextlib import closing
from dataclasses import replace
import json

import pytest

from ham_lme import cli, practice_definition as definitions, practice_session as practice
from ham_lme import practice_profile, practice_admin_menu as ui, program_scope
from ham_lme.database import connect
from ham_lme import examination_results as results
from ham_lme.answer_formats import ChoiceResponse
from ham_lme.pool_ingest import Assignment, ChoiceQuestionRecord, SourceRevision, install_revision
from ham_lme.session_scope import examination_scope

DAY="2026-12-10"
Q=ChoiceQuestionRecord("q1","1","Question?",(("yes","Yes"),("no","No")),
                       "single-choice",("yes",),"p1",False)
Q2=replace(Q,source_question="q2",wording="Second?")
Q3=replace(Q,source_question="q3",wording="Third?")
SRC=SourceRevision("provider-a","1","fixture",(Q,Q2,Q3),divisible=True,effective_from="2020-01-01")


@pytest.fixture
def data(sample_db):
    program_scope.create_program(sample_db,"math","Math",(("alpha","Alpha"),("beta","Beta")))
    install_revision(sample_db,SRC,b"a",assignments=(Assignment("math","alpha",("q1","q2")),
                                                    Assignment("math","beta")))
    install_revision(sample_db,replace(SRC,source_namespace="provider-b"),b"b",
                     assignments=(Assignment("math","alpha"),))
    install_revision(sample_db,replace(SRC,source_namespace="unassigned"),b"c")
    install_revision(sample_db,replace(SRC,source_namespace="synthetic",source_kind="synthetic"),b"d",
                     assignments=(Assignment("math","alpha"),))
    with closing(connect(sample_db)) as db:
        ids={r[0]:r[1] for r in db.execute("SELECT namespace,id FROM content_source")}
    return sample_db,ids


def define(path,ids,**kw):
    options=dict(source_quotas=((ids["provider-a"],1),(ids["provider-b"],2)),
                 profile_reference="Provider blueprint rev 1")
    options.update(kw)
    return definitions.create_definition(path,"math",("alpha",),"Profile",as_of=DAY,**options)


def test_profile_exact_quotas_provenance_and_subset(data,monkeypatch):
    path,ids=data
    did=define(path,ids)
    d=definitions.inspect_definition(path,did)
    assert d["authority"]=="administrator-profile" and d["question_count"]==3
    assert d["profile"]["source_quotas"]==[[ids["provider-a"],1],[ids["provider-b"],2]]
    class RNG:
        def sample(self,population,count):
            return population[-count:]
    monkeypatch.setattr(practice,"SystemRandom",RNG)
    sid=practice.start(path,did)
    sc=examination_scope(path,sid)
    records=sc["practice_profile"]["sources"]
    assert [r["count"] for r in records]==[1,2]
    assert [r["namespace"] for r in records]==["provider-a","provider-b"]
    assert all(r["revision"]=="1" and r["publication_id"]>0 for r in records)
    assert sorted(q for r in records for q in r["selected_ids"])==sc["memberships"]["alpha"]
    with closing(connect(path)) as db:
        for record in records:
            for qid in record["selected_ids"]:
                q=db.execute("SELECT source_id,source_question FROM source_question_revision WHERE question_id=?",(qid,)).fetchone()
                assert q["source_id"]==record["source_id"]
                assert not (q["source_id"]==ids["provider-a"] and q["source_question"]=="q3")


@pytest.mark.parametrize("which",["unassigned","synthetic","too_many","subset_excluded"])
def test_unavailable_profile_source_rejected(data,which):
    path,ids=data
    source=ids["provider-a"] if which in ("too_many","subset_excluded") else ids[which]
    with pytest.raises(ValueError):
        define(path,ids,source_quotas=((source,3 if which=="subset_excluded" else 100 if which=="too_many" else 1),))
    assert definitions.list_definitions(path)==[]


@pytest.mark.parametrize("quotas",[(),((True,1),),((1,True),),((1,0),),((1,10001),),
                                   ((1,1),(1,2)),((1,6000),(2,6000)),((2**63,1),),"bad"])
def test_invalid_quota_shapes(quotas):
    with pytest.raises(ValueError):
        practice_profile.normalize(quotas,"reference")


@pytest.mark.parametrize("reference",[None,"","bad\x1b[2J","x"*513])
def test_invalid_reference(reference):
    with pytest.raises(ValueError):
        practice_profile.normalize(((1,1),),reference)


def test_profile_rejects_mixed_qualification_and_count_override(data):
    path,ids=data
    with pytest.raises(ValueError,match="exactly one"):
        definitions.create_definition(path,"math",("alpha","beta"),"Profile",
            source_quotas=((ids["provider-a"],1),),profile_reference="blueprint")
    with pytest.raises(ValueError,match="locked count"):
        define(path,ids,count=3)
    did=define(path,ids)
    with pytest.raises(ValueError,match="override"):
        practice.start(path,did,overrides={"source_quotas":[]})
    assert practice.list_sittings(path)==[]


def test_profile_current_revision_then_quota_failure(data):
    path,ids=data
    did=define(path,ids,source_quotas=((ids["provider-a"],2),))
    before=practice.start(path,did)
    install_revision(path,replace(SRC,revision="2",effective_from="2026-01-01",
        questions=(replace(Q,source_revision="2",wording="Revised?"),Q2,Q3)),b"new")
    after=practice.start(path,did)
    assert examination_scope(path,before)["practice_profile"]["sources"][0]["revision"]=="1"
    assert examination_scope(path,after)["practice_profile"]["sources"][0]["revision"]=="2"
    install_revision(path,replace(SRC,revision="3",effective_from="2026-02-01",
        questions=(replace(Q,source_revision="2",wording="Revised?",status="retired"),Q2,Q3)),b"retired")
    with pytest.raises(ValueError,match="quota"):
        practice.start(path,did)
    assert len(practice.list_sittings(path))==2


def test_radio_builtin_source_profile(sample_db):
    sources=practice_profile.available(sample_db,"amateur-radio","T",synthetic=True)
    source,=sources
    assert source["namespace"]=="ncvec:T" and source["kind"]=="synthetic"
    did=definitions.create_definition(sample_db,"amateur-radio",("T",),"Synthetic profile",
          synthetic=True,source_quotas=((source["source_id"],3),),profile_reference="Test count only")
    sid=practice.start(sample_db,did)
    sc=examination_scope(sample_db,sid)
    assert len(sc["memberships"]["T"])==3 and sc["synthetic"]
    assert sc["practice_profile"]["sources"][0]["count"]==3


def test_profile_cli_and_menu_authoring(data,monkeypatch,capsys):
    path,ids=data
    cli.main(["--db",str(path),"admin","practice","create","math","CLI profile","--qualification","alpha",
              "--source-quota",str(ids["provider-a"]),"1","--profile-reference","Blueprint"])
    d=json.loads(capsys.readouterr().out)
    assert d["profile"]["reference"]=="Blueprint"
    picks=iter(["math",("alpha",),"genuine","profile",(str(ids["provider-b"]),),(),(),"confirm"])
    prompts=iter(["2","Blueprint B","Menu profile",""])
    monkeypatch.setattr(ui,"choose",lambda *a,**kw:next(picks))
    monkeypatch.setattr(ui,"edit_text",lambda *a,**kw:next(prompts))
    reports=[]
    monkeypatch.setattr(ui,"show_report",lambda screen,title,lines,**kw:reports.append(lines) or True)
    ui.create(None,path)
    rows=definitions.list_definitions(path)
    assert len(rows)==2
    d=definitions.inspect_definition(path,rows[-1]["id"])
    assert d["profile"]["source_quotas"]==[[ids["provider-b"],2]]
    assert any("not provider verified" in str(lines) for lines in reports)


def finish(path, sid):
    while current := practice.next_question(path, sid):
        position, question = current
        correct = next(i for i, (key, _) in enumerate(question.choices, 1) if key == "yes")
        practice.submit(path, sid, position, ChoiceResponse((correct,)), 1.0)


def test_results_keep_original_publication_after_source_update(data):
    path, ids = data
    did = define(path, ids)
    sid = practice._launch(path, did, as_of=DAY)
    finish(path, sid)
    original = results.read(path, sid)
    install_revision(path, replace(SRC, revision="2", effective_from="2026-01-01",
        questions=(replace(Q, source_revision="2", wording="Revised?"), Q2, Q3)), b"new")
    later = practice._launch(path, did, as_of=DAY)
    finish(path, later)
    before = path.read_bytes()
    assert results.read(path, sid) == original
    assert [(s.namespace, s.revision, s.count) for s in original.profile.sources] == [
        ("provider-a", "1", 1), ("provider-b", "1", 2)]
    updated = results.read(path, later).profile.sources[0]
    assert updated.revision == "2"
    assert updated.publication_id != original.profile.sources[0].publication_id
    lines = results.summary_lines(original)
    assert "Reference: Provider blueprint rev 1" in lines
    assert "Eligibility date: " + DAY in lines
    assert any("provider-a | Revision 1" in line and "Questions: 1" in line for line in lines)
    assert any("Provider verification unavailable" in line for line in lines)
    assert path.read_bytes() == before


def test_uniform_practice_results_do_not_infer_profile(data):
    path, _ = data
    did = definitions.create_definition(path, "math", ("alpha",), "Uniform", count=2, as_of=DAY)
    sid = practice._launch(path, did, as_of=DAY)
    finish(path, sid)
    report = results.read(path, sid)
    assert report.profile is None
    assert "PRACTICE SOURCES AT LAUNCH" not in results.summary_lines(report)


def test_profile_display_neutralizes_control_characters(data):
    path, ids = data
    sid = practice._launch(path, define(path, ids), as_of=DAY)
    finish(path, sid)
    report = results.read(path, sid)
    source = replace(report.profile.sources[0], namespace="provider\nname", revision="1\u202e")
    profile = replace(report.profile, reference="ref\x1b", sources=(source,))
    lines = results.summary_lines(replace(report, profile=profile))
    assert all(not any(c in line for c in "\n\x1b\u202e") for line in lines)
    assert profile.reference == "ref\x1b"
