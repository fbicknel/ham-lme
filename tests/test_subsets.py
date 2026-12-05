import json
import pytest
from ham_lme.engine import select_questions
from ham_lme.session import create_session
from ham_lme.subsets import save_subset, load_subset


def test_subset_roundtrip(sample_db,tmp_path):
    questions = select_questions(sample_db,2,"TGE",synthetic=True,as_of="2026-11-27",seed=42)
    sid = create_session(sample_db,questions)
    path = tmp_path/"subset.json"
    save_subset(sample_db,sid,path)
    assert [q.id for q in load_subset(sample_db,path)] == [q.id for q in questions]
    with pytest.raises(FileExistsError):
        save_subset(sample_db,sid,path)


def test_subset_duplicate(sample_db,tmp_path):
    questions = select_questions(sample_db,1,"TGE",synthetic=True,as_of="2026-11-27",seed=42)
    sid = create_session(sample_db,questions)
    path = tmp_path/"subset.json"
    save_subset(sample_db,sid,path)
    data = json.loads(path.read_text())
    data["questions"] *= 2
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError,match="Duplicate"):
        load_subset(sample_db,path)


def test_subset_missing(sample_db,tmp_path):
    path = tmp_path/"subset.json"
    path.write_text(json.dumps(dict(version=1,questions=[dict(license_class="T",revision="missing",official_id="T1A01")])))
    with pytest.raises(ValueError,match="Unavailable"):
        load_subset(sample_db,path)
