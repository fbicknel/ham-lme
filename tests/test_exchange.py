import pytest
import json
from ham_lme.plan import load_plan
from ham_lme.export import export_session
from ham_lme.engine import select_questions
from ham_lme.session import create_session, submit

def test_plan(tmp_path):
    p=tmp_path/"plan.yaml"
    p.write_text("version: 1\nname: Survey\nexam:\n  questions: 3\n  classes: [T, G]\n  randomize_answers: false\n")
    plan=load_plan(p)
    assert plan.questions==3 and plan.classes==("T","G")
    assert not plan.randomize_answers

@pytest.mark.parametrize("content",["version: 2","version: 1\nselection: {}","version: 1\nexam: {questions: 0, classes: [T]}","version: 1\nexam: {questions: 1, classes: [X]}","version: 1\nexam: {questions: 1, classes: [T], randomize_answers: 'false'}"])
def test_bad_plan(tmp_path,content):
    p=tmp_path/"plan.yaml"
    p.write_text(content)
    with pytest.raises(ValueError):
        load_plan(p)

def test_export(sample_db,tmp_path):
    questions=select_questions(sample_db,2,"T",synthetic=True,seed=1)
    sid=create_session(sample_db,questions)
    submit(sample_db,sid,0,"AC",3.5)
    target=export_session(sample_db,sid,tmp_path/"result.json")
    data=json.loads(target.read_text())
    assert data["version"]==1
    assert data["questions"][0]["attempt"]["elapsed_seconds"]==3.5
    assert data["questions"][0]["synthetic"]
    assert data["questions"][0]["topics"][0]["name"] == "fixture.arithmetic"
    assert data["questions"][0]["correct_displayed_choice"] == next(d for d,c in zip("ABCD",questions[0].choices) if c[0]==questions[0].correct_choice)
    assert data["questions"][1]["attempt"] is None
    assert data["statistics"]["overall"]["total"]==1
    assert data["questions"][0]["choices"][0]["original"]==questions[0].choices[0][0]
    with pytest.raises(ValueError):
        export_session(sample_db,sid,sample_db)
