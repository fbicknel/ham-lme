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
