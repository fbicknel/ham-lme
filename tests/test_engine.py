import pytest
from ham_lme.engine import select_questions, parse_answer, evaluate, statistics

def select(path, count=30, classes="TGE", **kwargs):
    return select_questions(path, count, classes, synthetic=True,
                            as_of="2026-11-27", **kwargs)

def test_selection(sample_db):
    questions = select(sample_db, seed=42)
    assert len({q.id for q in questions}) == 30
    assert all(q.revision == "fixture-2" for q in questions)
    assert all(not q.official_id.endswith("-11") for q in questions)
    assert questions == select(sample_db, seed=42)

def test_class_and_shortage(sample_db):
    assert all(q.license_class == "G" for q in select(sample_db, 10, "G"))
    with pytest.raises(ValueError):
        select(sample_db, 11, "G")

def test_no_synthetic_in_production(sample_db):
    with pytest.raises(ValueError):
        select_questions(sample_db, 1, "T")

def test_shuffle_independence(sample_db):
    a = select(sample_db, seed=7)
    b = select(sample_db, seed=7, shuffle_answers=False)
    assert [q.id for q in a] == [q.id for q in b]
    assert any(q.choices != r.choices for q,r in zip(a,b))
    assert all(tuple(c[0] for c in q.choices) == tuple("ABCD")
               for q in a if q.official_id.endswith("-09"))

@pytest.mark.parametrize("value,expected", [("CC",("C","C")),("b-r",("B","R")),
                                           (" AG ",("A","G")),("DE",("D","E"))])
def test_parse(value, expected):
    assert parse_answer(value) == expected

@pytest.mark.parametrize("value", ["", "A", "ACG", "XC", "AX", "A--C"])
def test_invalid(value):
    with pytest.raises(ValueError):
        parse_answer(value)

def test_scoring(sample_db):
    q = select(sample_db, 1, "T", seed=4)[0]
    correct = next(d for d,c in zip("ABCD",q.choices) if c[0]==q.correct_choice)
    wrong = next(d for d in "ABCD" if d!=correct)
    a = evaluate(q, correct+"C")
    b = evaluate(q, correct+"G")
    c = evaluate(q, wrong+"C")
    assert a.original_choice == q.correct_choice
    assert a.displayed_choice == correct
    result = statistics([a,b,c])
    assert result["overall"]["score"] == 2/3
    assert result["overall"]["mastery"] == 1/3
    assert result["overall"]["confidence"]["C"] == {"correct":1,"incorrect":1}
    assert result["classes"]["T"] == result["overall"]
    assert result["classes"]["G"]["score"] is None

def test_empty_statistics():
    assert statistics([])["overall"]["mastery"] is None


def test_reasoned_qualifies(sample_db):
    q = select(sample_db, 1, "T")[0]
    letter = next(d for d,c in zip("ABCD",q.choices) if c[0]==q.correct_choice)
    assert statistics([evaluate(q,letter+"R")])["overall"]["mastery"] == 1


def test_selection_telemetry_persisted(sample_db):
    import json
    from contextlib import closing
    from ham_lme.database import connect
    from ham_lme.session import create_session
    questions = select(sample_db, 3, "T", seed=42)
    with closing(connect(sample_db)) as db:
        assert db.execute("SELECT count(*) FROM exam_session").fetchone()[0] == 0
    sid = create_session(sample_db, questions)
    with closing(connect(sample_db)) as db:
        data = json.loads(db.execute("SELECT selection_telemetry FROM exam_session WHERE id=?", (sid,)).fetchone()[0])
    assert data["mode"] == "uniform"
    assert len(data["eligible"]) == 10
    assert all(weight == 1 for _, weight in data["eligible"])
    assert data["selected"] == [q.id for q in questions]


def test_coverage_first(sample_db):
    from ham_lme.session import create_session
    old = select(sample_db, 8, "T", seed=42)
    create_session(sample_db, old)
    fresh = select(sample_db, 3, "T", seed=42, coverage_first=True)
    old_ids = {q.id for q in old}
    assert len({q.id for q in fresh} - old_ids) == 2
    assert fresh.telemetry["mode"] == "coverage-first"
    assert set(fresh.telemetry["priority"]) == {q.id for q in fresh} - old_ids
    create_session(sample_db, fresh)
    assert len(select(sample_db, 3, "T", coverage_first=True)) == 3
