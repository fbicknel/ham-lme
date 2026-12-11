"""Structured source/candidate presentation and read-only navigation."""
import curses
from copy import deepcopy
import pytest
from ham_lme import admin_reports, admin_menu, selector
from ham_lme.menu_layout import message_frame

URL="https://example.org/"+ "abcdef"*30
DIGEST="12345678"*8
PUBLICATION=dict(id=1,revision="2026-02-19",effective_from="2026-07-01",
    effective_to="2030-06-30",installed_at="2026-11-28 01:58:27",source=URL,source_checksum=DIGEST)
SOURCE=dict(id=3,namespace="ncvec:T",kind="official",divisible=0,radio_class="T",
    publications=1,assignments=0,as_of="2026-12-11",current_publication=PUBLICATION,
    publication_history=[PUBLICATION],qualification_assignments=[],selectable_questions=[])
CSV=dict(namespace="math",revision="1",kind="practice",divisible=True,
    effective_from="2026-01-01",effective_to="9999-12-31",source=URL,checksum=DIGEST,
    population={"active":2,"deprecated":0,"retired":0,"archived":0},
    added=["q1","q2"],missing=[],changed=[],status_changed=[],reference_changed=[],unchanged=[],
    pending_subset_reviews=[],instruction_reviews=[],assignments=[])
RADIO=dict(baseline=DIGEST,entries=[dict(license_class="T",metadata={
    "revision":"1","source":URL,"effective_from":"2026-01-01","effective_to":"2030-01-01"},
    checksum=DIGEST,active=5,withdrawn=1,changes={"added":["T1A01"],"unchanged":4})])


def test_source_overview_is_short_and_does_not_duplicate_provenance():
    pages=admin_reports.source_pages(SOURCE)
    lines=pages[0][2]
    assert "Namespace: ncvec:T" in lines
    assert "Divisibility: Indivisible" in lines
    assert "Revision: 2026-02-19" in lines
    assert "Explicit qualification assignments: 0" in lines
    assert sum("2026-02-19" in l for l in lines)==1
    assert not any(URL in l or DIGEST in l for l in lines)
    provenance=next(p[2] for p in pages if p[0]=="provenance:1")
    assert URL in provenance and DIGEST in provenance
    assert SOURCE["current_publication"]==PUBLICATION


def test_no_current_publication_and_assignment_details():
    source=deepcopy(SOURCE)
    source.update(current_publication=None,radio_class=None,
                  qualification_assignments=[dict(id=9,program_code="math",qualification_code="basic",
                      mode="subset",authority="local",selected_identities=["q1","q2"])])
    pages=admin_reports.source_pages(source)
    assert "No effective publication." in pages[0][2]
    assert "math / basic" in pages[-1][2] and "q2" in pages[-1][2]


@pytest.mark.parametrize("report",[CSV,RADIO])
def test_candidate_summary_counts_and_full_report(report):
    pages=admin_reports.candidate_pages(report)
    assert "STAGED, NOT INSTALLED" in pages[0][2][0]
    assert not any(URL in line or DIGEST in line for line in pages[0][2])
    assert any(URL in line for line in pages[-1][2])
    assert any(DIGEST in line for line in pages[-1][2])


@pytest.mark.parametrize("width",[24,72,140])
def test_report_line_breaks_and_long_values_scroll(width):
    messages=["FIRST: one\nSECOND: two","",URL,DIGEST,"LAST: end"]
    # All wrapped report rows are reachable, even when narrow.
    content=[]
    for offset in range(300):
        frame,actual=message_frame("Details",messages,offset,10,width,guidance="Back")
        assert all(0<=l.y<10 and 0<=l.x and l.x+len(l.text)<=width-1 for l in frame.lines)
        rows=[l.text.strip() for l in frame.lines if l.role=="normal" and l.text.strip() not in ("│","|")]
        content.extend(rows)
        if actual<offset:
            break
    assert any("FIRST: one"==l for l in content)
    assert any("SECOND: two"==l for l in content)
    assert any("LAST: end"==l for l in content)
    frame,_=message_frame("Details",[URL],0,200,width,guidance="Back")
    pieces=[l.text.strip() for l in frame.lines if l.role=="normal" and l.text.strip() not in ("│","|")]
    assert "".join(pieces)==URL


def test_view_navigates_and_preserves_selected_section(monkeypatch):
    shown=[]
    selected=[]
    answers=iter(["history","provenance:1","back"])
    monkeypatch.setattr(admin_reports,"show_report",lambda screen,title,lines,**kw:shown.append((title,lines)) or True)
    def choose(screen,title,items,**kw):
        selected.append(kw["initial_key"])
        return next(answers)
    monkeypatch.setattr(admin_reports,"choose",choose)
    assert not admin_reports.view(None,"Source details",admin_reports.source_pages(SOURCE))
    assert selected==["overview","history","provenance:1"]
    assert URL in shown[2][1]


@pytest.mark.parametrize("ack,selection,expected",[(False,"continue",False),(True,None,False),
    (True,"back",False),(True,"continue",True)])
def test_report_cancel_or_explicit_continue(monkeypatch,ack,selection,expected):
    monkeypatch.setattr(admin_reports,"show_report",lambda *a,**kw:ack)
    def choose(*a,**kw):
        assert ack
        return selection
    monkeypatch.setattr(admin_reports,"choose",choose)
    assert admin_reports.view(None,"Review",admin_reports.candidate_pages(CSV),
                              continue_label="Continue")==expected


def test_cancelled_candidate_review_cannot_install(monkeypatch):
    monkeypatch.setattr(admin_menu,"_candidate",lambda *a:"csv")
    monkeypatch.setattr(admin_menu.acquisition,"reviewed",lambda *a:(CSV,DIGEST))
    monkeypatch.setattr(admin_menu,"view",lambda *a,**kw:False)
    monkeypatch.setattr(admin_menu,"_confirm",lambda *a:pytest.fail("confirmation after cancellation"))
    monkeypatch.setattr(admin_menu.acquisition,"commit",lambda *a,**kw:pytest.fail("installed"))
    admin_menu.execute(None,None,"admin-commit-candidate")
