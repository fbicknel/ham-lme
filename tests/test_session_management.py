from ham_lme.engine import select_questions
from ham_lme.session import create_session, resolve_session, rename_session, archive_session, list_sessions, latest_unfinished, session_status, submit
import pytest
import sqlite3

def test_session_names_and_archive(sample_db):
    questions = select_questions(sample_db,1,"T",synthetic=True,seed=1)
    sid = create_session(sample_db,questions,name="  General Practice  ")
    assert resolve_session(sample_db,"GENERAL PRACTICE") == sid
    assert session_status(sample_db,sid)["name"] == "General Practice"
    with pytest.raises(sqlite3.IntegrityError):
        create_session(sample_db,questions,name="general practice")
    with pytest.raises(ValueError):
        rename_session(sample_db,sid,"123")
    archive_session(sample_db,sid)
    assert not list_sessions(sample_db)
    assert list_sessions(sample_db,include_archived=True)[0]["archived"]
    with pytest.raises(ValueError):
        latest_unfinished(sample_db)
    archive_session(sample_db,sid,False)
    assert latest_unfinished(sample_db) == sid
    rename_session(sample_db,sid,None)
    assert session_status(sample_db,sid)["name"] is None
