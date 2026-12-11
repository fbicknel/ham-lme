"""Candidate integrity at exact-byte, publication, and cleanup boundaries."""
from contextlib import closing
import os
from pathlib import Path
import pytest

from ham_lme import admin_acquisition as acquire, candidate_io as files, pool_stage, source_stage
from ham_lme.database import connect
from ham_lme.pool_sync import pull
from test_admin_acquisition import META, RAW, stage_radio


def stage(path,tmp_path,kind):
    if kind=="ncvec":
        stage_radio(path,tmp_path)
    else:
        doc=tmp_path/"input.csv"
        doc.write_bytes(RAW)
        acquire.stage_csv_local(path,doc,META)
    return acquire.candidate_path(path,kind)


@pytest.mark.parametrize("kind",["csv","ncvec"])
def test_review_and_install_read_exactly_once(sample_db,tmp_path,monkeypatch,kind):
    candidate=stage(sample_db,tmp_path,kind)
    original=files.read
    calls=[]
    def read(*args,**kwargs):
        calls.append(args[0])
        return original(*args,**kwargs)
    monkeypatch.setattr(files,"read",read)
    report,digest=acquire.reviewed(sample_db,kind)
    assert calls==[candidate]
    calls.clear()
    assert acquire.commit(sample_db,kind,expected=digest)["installed"]
    assert calls==[candidate] and not candidate.exists()


@pytest.mark.parametrize("kind",["csv","ncvec"])
@pytest.mark.parametrize("operation",["commit","discard"])
def test_lock_blocks_other_writer(sample_db,tmp_path,kind,operation):
    candidate=stage(sample_db,tmp_path,kind)
    before=sample_db.read_bytes()
    data=candidate.read_bytes()
    with files.locked(candidate):
        with pytest.raises(ValueError,match="busy"):
            getattr(acquire,operation)(sample_db,kind)
    assert sample_db.read_bytes()==before and candidate.read_bytes()==data


@pytest.mark.parametrize("kind",["csv","ncvec"])
def test_replacement_after_read_rolls_back(sample_db,tmp_path,monkeypatch,kind):
    candidate=stage(sample_db,tmp_path,kind)
    before=sample_db.read_bytes()
    _,digest=acquire.reviewed(sample_db,kind)
    original=files.read
    replacement=tmp_path/"replacement"
    replacement.write_bytes(candidate.read_bytes()+b"\n")
    def read(*args,**kwargs):
        snapshot=original(*args,**kwargs)
        replacement.replace(candidate)
        return snapshot
    monkeypatch.setattr(files,"read",read)
    with pytest.raises(ValueError,match="changed during operation"):
        acquire.commit(sample_db,kind,expected=digest)
    assert sample_db.read_bytes()==before and candidate.read_bytes().endswith(b"\n")


@pytest.mark.parametrize("kind",["csv","ncvec"])
def test_postcommit_replacement_is_not_removed(sample_db,tmp_path,monkeypatch,kind):
    candidate=stage(sample_db,tmp_path,kind)
    original=files.remove
    def remove(snapshot,**kw):
        replacement=tmp_path/"replacement"
        replacement.write_bytes(b"new candidate")
        replacement.replace(candidate)
        return original(snapshot,**kw)
    monkeypatch.setattr(files,"remove",remove)
    with pytest.warns(RuntimeWarning,match="Installation committed"):
        assert acquire.commit(sample_db,kind)["installed"]
    assert candidate.read_bytes()==b"new candidate"


@pytest.mark.parametrize("kind",["csv","ncvec"])
def test_candidate_size_limit(sample_db,tmp_path,monkeypatch,kind):
    candidate=stage(sample_db,tmp_path,kind)
    before=sample_db.read_bytes()
    monkeypatch.setattr(files,"MAX_CANDIDATE_BYTES",10)
    for fn in (acquire.review,acquire.commit,acquire.discard):
        with pytest.raises(ValueError,match="candidate size"):
            fn(sample_db,kind)
    assert candidate.exists() and sample_db.read_bytes()==before


def test_atomic_publish_no_clobber(tmp_path):
    path=tmp_path/"candidate"
    files.publish(path,b"first")
    with pytest.raises(FileExistsError):
        files.publish(path,b"second")
    assert path.read_bytes()==b"first"
    assert path.stat().st_mode&0o777==0o600
    assert sorted(p.name for p in tmp_path.iterdir())==["candidate","candidate.lock"]


@pytest.mark.parametrize("kind",["symlink","hardlink","fifo","directory"])
def test_direct_backend_rejects_unsafe_candidate(sample_db,tmp_path,kind):
    target=tmp_path/"target"
    target.write_bytes(b"not candidate")
    path=tmp_path/"candidate"
    if kind=="symlink":
        path.symlink_to(target)
    elif kind=="hardlink":
        path.hardlink_to(target)
    elif kind=="fifo":
        os.mkfifo(path)
    else:
        path.mkdir()
    for backend in (source_stage,pool_stage):
        with pytest.raises(ValueError,match="Unsafe candidate"):
            backend.review(path)
        with pytest.raises(ValueError,match="Unsafe candidate"):
            backend.commit(sample_db,path)
        with pytest.raises(ValueError,match="Unsafe candidate"):
            backend.discard(path)
    assert target.read_bytes()==b"not candidate"


@pytest.mark.parametrize("force,install",[(True,False),(False,True),(True,True)])
def test_legacy_pull_never_removes_pending_candidate(sample_db,tmp_path,monkeypatch,force,install):
    candidate=stage(sample_db,tmp_path,"ncvec")
    data=candidate.read_bytes()
    monkeypatch.setattr("ham_lme.pool_sync.discover_cached",lambda *a,**kw:pytest.fail("network"))
    with pytest.raises(ValueError,match="Candidate exists"):
        pull(sample_db,candidate,tmp_path/"cache",force=force,install=install)
    assert candidate.read_bytes()==data


def test_legacy_commit_refuses_database_alias(sample_db):
    before=sample_db.read_bytes()
    with pytest.raises(ValueError,match="overwrite database"):
        pool_stage.commit(sample_db,sample_db)
    assert sample_db.read_bytes()==before
