import json
import pytest
from ham_lme.pool_sync import select_document, pull

def test_revision_selection():
    old = "https://ncvec.org/Pool%20Nov%208%202024.docx"
    new = "https://ncvec.org/Pool%20Feb%204%202026.docx"
    assert select_document([old,new]) == ("2026-02-04",new)
    assert select_document([new,old]) == ("2026-02-04",new)
    with pytest.raises(ValueError):
        select_document([new, "https://ncvec.org/Other%20Feb%204%202026.docx"])
    with pytest.raises(ValueError):
        select_document([old,"https://ncvec.org/undated.docx"])

def test_pending_candidate(tmp_path):
    candidate = tmp_path/"candidate.json"
    candidate.write_text(json.dumps(dict(version=1,baseline="test",entries=[])))
    assert pull(tmp_path/"db",candidate,tmp_path/"cache") == {"baseline":"test","entries":[]}
    assert not (tmp_path/"cache").exists()
