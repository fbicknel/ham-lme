from zipfile import ZipFile
from contextlib import closing
import pytest
from ham_lme.database import migrate, connect
from ham_lme.pool_stage import stage, review, commit, discard

def document(path, wording):
    paragraphs = ["FCC Element 2 Question Pool", "T1A Group", "T1A01 (A)",
                  wording, "A. One", "B. Two", "C. Three", "D. Four",
                  "~~", "~~~end of question pool text~~~"]
    xml = '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
    xml += ''.join(f'<w:p><w:r><w:t>{p}</w:t></w:r></w:p>' for p in paragraphs)
    with ZipFile(path, "w") as z:
        z.writestr("word/document.xml", xml + "</w:body></w:document>")
    return path

def test_stage(tmp_path):
    db = tmp_path/"db"
    migrate(db)
    candidate = tmp_path/"candidate.json"
    meta = dict(revision="r1", effective_from="2026-07-01", effective_to="2030-06-30", source="official")
    doc = document(tmp_path/"one.docx", "Question?")
    result = stage(db, candidate, [(doc,meta)])
    assert result == review(candidate)
    original = candidate.read_bytes()
    with pytest.raises(ValueError):
        stage(db, candidate, [])
    assert candidate.read_bytes() == original
    with closing(connect(db)) as conn:
        assert conn.execute("SELECT count(*) FROM pool").fetchone()[0] == 0
    other = tmp_path/"other.json"
    stage(db, other, [(doc,meta)])
    assert len(commit(db, candidate)) == 1
    assert not candidate.exists()
    with pytest.raises(ValueError, match="baseline changed"):
        commit(db, other)
    assert other.exists()
    discard(other)
    assert not other.exists()
