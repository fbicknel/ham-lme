from hashlib import sha256
from types import SimpleNamespace
import pytest
from ham_lme.database import connect
from ham_lme.engine import select_questions
from ham_lme.figure_viewer import figure_bytes, FigureManager

def test_viewer(sample_db,tmp_path,monkeypatch):
    q = select_questions(sample_db,1,"T",synthetic=True)[0]
    data = b"\x89PNG\r\n\x1a\nexample"
    with connect(sample_db) as db:
        pid = db.execute("SELECT pool_id FROM question WHERE id=?",(q.id,)).fetchone()[0]
        db.execute("INSERT INTO pool_figure VALUES(?,?,?,?)",(pid,"T-1",sha256(data).hexdigest(),data))
    assert figure_bytes(sample_db,q.id,"T1") == data
    calls = []
    backend = SimpleNamespace(show=lambda *args: calls.append(args),
                              close_all=lambda: calls.append("closed"))
    with FigureManager(backend) as manager:
        manager.show(sample_db, SimpleNamespace(id=q.id, figure="T1"))
        assert calls[0] == (sha256(data).hexdigest(), "T1", data)
    assert calls[-1] == "closed"
    with pytest.raises(ValueError,match="unavailable"):
        figure_bytes(sample_db,q.id,"T-2")
    with connect(sample_db) as db:
        db.execute("UPDATE pool_figure SET checksum='bad'")
    with pytest.raises(ValueError,match="checksum"):
        figure_bytes(sample_db,q.id,"T-1")
