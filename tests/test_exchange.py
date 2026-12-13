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


@pytest.fixture
def export_sitting(sample_db):
    questions = select_questions(sample_db, 2, "T", synthetic=True, seed=12,
                                 as_of="2026-12-10")
    return create_session(sample_db, questions)


@pytest.mark.parametrize("generated", [False, True])
@pytest.mark.parametrize("existing", [False, True])
def test_export_rejects_link_leaf(sample_db, export_sitting, tmp_path, monkeypatch,
                                  generated, existing):
    monkeypatch.chdir(tmp_path)
    destination = tmp_path / "exports" / f"{sample_db.stem}-session-{export_sitting}.json"
    destination.parent.mkdir()
    other = tmp_path / "unrelated"
    if existing:
        other.write_bytes(b"keep")
    destination.symlink_to(other)
    with pytest.raises(ValueError, match="regular file"):
        export_session(sample_db, export_sitting, None if generated else destination)
    assert destination.is_symlink()
    assert list(destination.parent.iterdir()) == [destination]
    if existing:
        assert other.read_bytes() == b"keep"
    else:
        assert not other.exists()


@pytest.mark.parametrize("suffix", ["-wal", "-shm", "-journal"])
def test_export_reserves_sqlite_names(sample_db, export_sitting, suffix):
    target = sample_db.with_name(sample_db.name + suffix)
    with pytest.raises(ValueError, match="SQLite sidecar"):
        export_session(sample_db, export_sitting, target)
    assert not target.exists()


def test_export_rejects_database_hardlink(sample_db, export_sitting, tmp_path):
    alias = tmp_path / "alias.json"
    alias.hardlink_to(sample_db)
    with pytest.raises(ValueError, match="overwrite database"):
        export_session(sample_db, export_sitting, alias)
    assert alias.samefile(sample_db)


def test_export_replaces_regular_file_privately(sample_db, export_sitting, tmp_path):
    target = tmp_path / "private" / "history.json"
    assert export_session(sample_db, export_sitting, target) == target
    assert target.parent.stat().st_mode & 0o077 == 0
    target.chmod(0o644)
    submit(sample_db, export_sitting, 0, "AC", 1.5)
    export_session(sample_db, export_sitting, target)
    assert target.stat().st_mode & 0o077 == 0
    assert json.loads(target.read_text())["statistics"]["overall"]["total"] == 1
    assert list(target.parent.iterdir()) == [target]
