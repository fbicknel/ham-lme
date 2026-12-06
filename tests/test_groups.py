import sqlite3
import pytest
from ham_lme.engine import select_questions
from ham_lme.session import create_session, discard_session
from ham_lme.groups import (create_group, add_member, group_details, list_groups,
                            rename_group, archive_group, fold_group)


def test_group_persistence(sample_db):
    questions = select_questions(sample_db, 4, "T", synthetic=True)
    ids = [q.id for q in questions]
    gid = create_group(sample_db, "Complete Tech", ids)
    first = create_session(sample_db, questions[:2])
    second = create_session(sample_db, questions[2:])
    add_member(sample_db, gid, first)
    add_member(sample_db, gid, second)
    assert group_details(sample_db, gid)["folded"] == 1
    rename_group(sample_db, gid, "Tech study")
    fold_group(sample_db, gid, False)
    details = group_details(sample_db, gid)
    assert details["name"] == "Tech study"
    assert details["folded"] == 0
    assert details["target_ids"] == sorted(ids)
    assert details["session_ids"] == [first, second]
    archive_group(sample_db, gid)
    assert list_groups(sample_db) == []
    assert list_groups(sample_db, include_archived=True)[0]["id"] == gid
    archive_group(sample_db, gid, False)
    assert list_groups(sample_db)[0]["id"] == gid


def test_group_constraints_and_deletion(sample_db):
    questions = select_questions(sample_db, 2, "T", synthetic=True)
    ids = [q.id for q in questions]
    gid = create_group(sample_db, "First", ids)
    with pytest.raises(sqlite3.IntegrityError):
        create_group(sample_db, " FIRST ", ids)
    with pytest.raises(ValueError):
        create_group(sample_db, "Duplicate target", ids + ids)
    with pytest.raises(sqlite3.IntegrityError):
        create_group(sample_db, "Missing revision", [-1])
    other = create_group(sample_db, "Second", ids)
    sid = create_session(sample_db, questions)
    add_member(sample_db, gid, sid)
    with pytest.raises(sqlite3.IntegrityError):
        add_member(sample_db, other, sid)
    discard_session(sample_db, sid)
    assert group_details(sample_db, gid)["session_ids"] == []
    assert group_details(sample_db, gid)["target_ids"] == sorted(ids)
    assert len(list_groups(sample_db)) == 2


def test_generate_group_partition(sample_db):
    from ham_lme.groups import generate_group
    from ham_lme.database import connect
    from contextlib import closing
    gid = generate_group(sample_db, "All Tech", 4, "T", synthetic=True, seed=42)
    details = group_details(sample_db, gid)
    assert len(details["target_ids"]) == 10
    assert len(details["session_ids"]) == 3
    with closing(connect(sample_db)) as db:
        chunks = [[r[0] for r in db.execute(
            "SELECT question_id FROM adaptive_candidate WHERE session_id=? AND initial=1",
            (sid,))] for sid in details["session_ids"]]
    assert list(map(len,chunks)) == [4,4,2]
    assert sorted(q for chunk in chunks for q in chunk) == details["target_ids"]


def test_generate_unallocated_and_rollback(sample_db):
    from ham_lme.groups import generate_group
    from ham_lme.session import list_sessions
    questions = select_questions(sample_db, 2, "T", synthetic=True)
    create_session(sample_db, questions)
    create_session(sample_db, questions, name="Collision [2/2]")
    before = list_sessions(sample_db)
    with pytest.raises(sqlite3.IntegrityError):
        generate_group(sample_db, "Collision", 4, "T", synthetic=True,
                       coverage="unallocated", adaptive=False)
    assert list_groups(sample_db) == []
    assert list_sessions(sample_db) == before
    gid = generate_group(sample_db, "Remaining", 4, "T", synthetic=True,
                         coverage="unallocated", adaptive=False)
    details = group_details(sample_db, gid)
    assert len(details["target_ids"]) == 8
    assert not set(details["target_ids"]) & {q.id for q in questions}
    assert len(details["session_ids"]) == 2


def test_group_progress(sample_db):
    from ham_lme.groups import generate_group, group_progress
    from ham_lme.session import next_question, submit
    gid = generate_group(sample_db, "Progress", 1, "T", synthetic=True, adaptive=False)
    first, second, *_ = group_details(sample_db, gid)["session_ids"]
    initial = group_progress(sample_db, gid)
    assert (initial["target"], initial["allocated"], initial["members"]) == (10,10,10)
    assert initial["practiced"] == initial["completed"] == initial["attempts"] == 0
    assert initial["accuracy"] is None
    position, _ = next_question(sample_db, first)
    submit(sample_db, first, position, "AC", 1)
    report = group_progress(sample_db, gid)
    assert report["practiced"] == report["completed"] == report["attempts"] == 1
    assert report["accuracy"] in (0,1)
    discard_session(sample_db, second)
    report = group_progress(sample_db, gid)
    assert (report["target"], report["allocated"], report["members"]) == (10,9,9)


def test_verify_group(sample_db):
    from ham_lme.groups import generate_group, verify_group
    gid = generate_group(sample_db, "Verify", 4, "T", synthetic=True)
    assert verify_group(sample_db, gid)["valid"]
    sid = group_details(sample_db, gid)["session_ids"][0]
    discard_session(sample_db, sid)
    report = verify_group(sample_db, gid)
    assert not report["valid"]
    assert len(report["missing"]) == 4
    assert report["allocated"] == 6
    assert not report["duplicates"] and not report["unexpected"]


def test_verify_duplicate_and_unexpected(sample_db):
    from ham_lme.groups import verify_group
    questions = select_questions(sample_db, 3, "T", synthetic=True)
    gid = create_group(sample_db, "Discrepancies", [questions[0].id, questions[1].id])
    first = create_session(sample_db, questions[:1])
    second = create_session(sample_db, [questions[0], questions[2]])
    add_member(sample_db, gid, first)
    add_member(sample_db, gid, second)
    report = verify_group(sample_db, gid)
    assert not report["valid"]
    assert report["missing"] == [questions[1].id]
    assert report["unexpected"] == [questions[2].id]
    assert report["duplicates"] == {questions[0].id: [first, second]}


def test_repair_group(sample_db):
    from ham_lme.groups import generate_group, verify_group, repair_group
    gid = generate_group(sample_db, "Repair", 4, "T", synthetic=True)
    original = group_details(sample_db, gid)
    discard_session(sample_db, original["session_ids"][0])
    created = repair_group(sample_db, gid, 3, adaptive=False)
    assert len(created) == 2
    assert verify_group(sample_db, gid)["valid"]
    assert group_details(sample_db, gid)["session_ids"] == original["session_ids"][1:] + created
    assert group_details(sample_db, gid)["target_ids"] == original["target_ids"]
    assert repair_group(sample_db, gid, 3) == []
