from hashlib import sha256
from types import SimpleNamespace
import pytest
from ham_lme.database import connect
from ham_lme.engine import select_questions
from ham_lme.figure_viewer import figure_bytes, show_figures

def test_viewer(sample_db,tmp_path,monkeypatch):
    q = select_questions(sample_db,1,"T",synthetic=True)[0]
    data = b"\x89PNG\r\n\x1a\nexample"
    with connect(sample_db) as db:
        pid = db.execute("SELECT pool_id FROM question WHERE id=?",(q.id,)).fetchone()[0]
        db.execute("INSERT INTO pool_figure VALUES(?,?,?,?)",(pid,"T-1",sha256(data).hexdigest(),data))
    assert figure_bytes(sample_db,q.id,"T1") == data
    calls = []
    monkeypatch.setattr("ham_lme.figure_viewer.subprocess.Popen",lambda args,**kwargs:calls.append(args))
    assert show_figures(sample_db,SimpleNamespace(id=q.id,figure="T1"),tmp_path) == 1
    assert calls[0][0] == "xdg-open"
    assert next(tmp_path.glob("*.png")).read_bytes() == data
    with pytest.raises(ValueError,match="unavailable"):
        figure_bytes(sample_db,q.id,"T-2")
    with connect(sample_db) as db:
        db.execute("UPDATE pool_figure SET checksum='bad'")
    with pytest.raises(ValueError,match="checksum"):
        figure_bytes(sample_db,q.id,"T-1")
