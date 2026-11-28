from zipfile import ZipFile
import pytest
from ham_lme.pool_parser import parse_docx, parse_block

def test_pool(tmp_path):
    path = tmp_path / "pool.docx"
    lines = ["E1A01 (D) [97.1]", "FCC Element 4 Question Pool",
             "Effective July 1, 2024", "E1A Rules",
             "E1A01 (A) [97.2]", "Question?", "A. First",
             "B. Second", "C. Third", "D.Fourth", "~~",
             "E1A02 Question Deleted (section not renumbered)", "~~",
             "~~~end of question pool text~~~"]
    xml = '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>' + ''.join(f'<w:p><w:r><w:t>{s}</w:t></w:r></w:p>' for s in lines) + '</w:body></w:document>'
    with ZipFile(path, "w") as z:
        z.writestr("word/document.xml", xml)
        z.writestr("word/media/image1.png", b"fixture")
    pool = parse_docx(path)
    assert pool.license_class == "E"
    assert pool.groups == {"E1A": "Rules"}
    q, deleted = pool.questions
    assert q.correct_choice == "A"
    assert q.citation == "[97.2]"
    assert q.choices[-1] == ("D", "Fourth")
    assert deleted.withdrawn and deleted.correct_choice is None
    assert deleted.choices == ()
    assert q.checksum == parse_docx(path).questions[0].checksum
    assert pool.images["word/media/image1.png"] == b"fixture"

def test_missing_choice():
    with pytest.raises(ValueError):
        parse_block(["T1A01 (A)", "Question?", "A. First"])

def test_figure_reference():
    q = parse_block(["E7G01 (A)", "See Figure E73?", "A. One",
                     "B. Two", "C. Three", "D. Four"])
    assert q.figures == ("E73",)
    assert not q.shuffle_safe
