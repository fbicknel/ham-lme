import pytest
from ham_lme.engine import select_questions
from ham_lme.plan import load_plan

def test_targeted(sample_db,tmp_path):
    opts = dict(synthetic=True, as_of="2026-11-27", seed=42)
    available = select_questions(sample_db, 10, "T", **opts)
    required = available[0].official_id
    planfile = tmp_path/"plan.yaml"
    planfile.write_text(f"""version: 1
exam:
  questions: 5
  classes: [T, G, E]
  include: [{required}]
  quotas: {{T: 2, G: 1, E: 2}}
""")
    p = load_plan(planfile)
    result = select_questions(sample_db,p.questions,p.classes,include=p.include,quotas=p.quotas,**opts)
    assert required in {q.official_id for q in result}
    assert len({q.id for q in result}) == 5
    assert {c:sum(q.license_class == c for q in result) for c in "TGE"} == p.quotas
    assert result == select_questions(sample_db,p.questions,p.classes,include=p.include,quotas=p.quotas,**opts)
    with pytest.raises(ValueError,match="Unavailable"):
        select_questions(sample_db,5,"TGE",include=["invalid"],**opts)
    with pytest.raises(ValueError,match="quota"):
        select_questions(sample_db,5,"TGE",include=[required],quotas={"T":0,"G":3,"E":2},**opts)
