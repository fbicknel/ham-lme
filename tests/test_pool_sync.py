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

def test_pending_candidate(tmp_path, sample_db):
    from ham_lme.pool_stage import stage
    from test_admin_acquisition import radio_document
    candidate = tmp_path/"candidate.json"
    doc = radio_document(tmp_path/"fixture.docx")
    report = stage(sample_db,candidate,[(doc,dict(revision="r1",
        effective_from="2026-07-01",effective_to="2030-06-30",source="fixture"))])
    original = candidate.read_bytes()
    assert pull(sample_db,candidate,tmp_path/"cache") == report
    assert candidate.read_bytes()==original
    assert not (tmp_path/"cache").exists()


def test_empty_pending_candidate_rejected_without_network(tmp_path):
    candidate = tmp_path/"candidate.json"
    candidate.write_text(json.dumps(dict(version=1,baseline="test",entries=[])))
    original = candidate.read_bytes()
    with pytest.raises(ValueError,match="Invalid candidate"):
        pull(tmp_path/"db",candidate,tmp_path/"cache")
    assert candidate.read_bytes()==original
    assert not (tmp_path/"cache").exists()


def test_extra_sept_revision():
    old = "https://ncvec.org/downloads/2024-2028%20Extra%20Class%20Question%20Pool%20and%20Syllabus%20Public%20Release%20with%203rd%20Errata%20Sept%2025%202025.docx"
    new = "https://ncvec.org/downloads/2024-2028%20Extra%20Class%20Question%20Pool%20and%20Syllabus%20Public%20Release%20with%204th%20Errata%20Feb%204%202026.docx"
    assert select_document([old,new]) == ("2026-02-04",new)
