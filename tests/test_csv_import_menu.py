"""CSV import guidance, desktop chooser dispatch, cancellation and terminal fallback."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from ham_lme import file_chooser as fc, csv_import_menu as cm, admin_menu
from ham_lme.csv_adapter import CSVMetadata, REQUIRED


@pytest.fixture
def file(tmp_path):
    p=tmp_path/"Questions with spaces.csv"
    p.write_text(cm.EXAMPLE)
    return p


def test_example_is_valid_adapter_input():
    source=CSVMetadata("example","1")(cm.EXAMPLE.encode(),"fixture")
    assert len(source.questions)==2
    assert source.questions[0].correct_ids==("yes",)
    assert source.questions[1].correct_ids==("a","c")
    assert cm.EXAMPLE.splitlines()[0]==",".join(REQUIRED)


@pytest.mark.parametrize("desktop,backend",[("GNOME","zenity"),("KDE","kdialog")])
def test_desktop_chooser_arguments_and_literal_filename(monkeypatch,file,desktop,backend):
    monkeypatch.setenv("WAYLAND_DISPLAY","wayland-0")
    monkeypatch.setenv("XDG_CURRENT_DESKTOP",desktop)
    monkeypatch.setattr(fc.shutil,"which",lambda name:"/usr/bin/"+name)
    calls=[]
    def run(args,**kwargs):
        calls.append((args,kwargs))
        return SimpleNamespace(returncode=0,stdout=str(file).encode()+b"\n",stderr=b"")
    monkeypatch.setattr(fc.subprocess,"run",run)
    assert fc.desktop_csv(directory=file.parent)==file
    args,kwargs=calls[0]
    assert args[0]=="/usr/bin/"+backend
    assert any("*.csv" in arg for arg in args)
    assert not kwargs.get("shell",False)
    assert len(calls)==1


def test_headless_does_not_launch(monkeypatch):
    monkeypatch.delenv("DISPLAY",raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY",raising=False)
    monkeypatch.setattr(fc.subprocess,"run",lambda *a,**kw:pytest.fail("desktop launched"))
    with pytest.raises(fc.DesktopUnavailable):
        fc.desktop_csv()


def test_desktop_cancel_does_not_open_terminal_browser(monkeypatch):
    monkeypatch.setattr(fc,"desktop_csv",lambda **kw:None)
    monkeypatch.setattr(fc,"terminal_csv",lambda *a,**kw:pytest.fail("unexpected fallback"))
    assert fc.browse_csv(None) is None


@pytest.mark.parametrize("stderr",[b"",b"GTK toolkit warning"])
def test_native_cancel_return_code(monkeypatch,stderr):
    monkeypatch.setenv("DISPLAY",":0")
    monkeypatch.setattr(fc.shutil,"which",lambda n:"/usr/bin/"+n)
    calls=[]
    def run(*a,**kw):
        calls.append(a)
        return SimpleNamespace(returncode=1,stdout=b"",stderr=stderr)
    monkeypatch.setattr(fc.subprocess,"run",run)
    assert fc.desktop_csv() is None
    assert len(calls)==1


def test_unavailable_desktop_uses_terminal_after_notice(monkeypatch,file):
    def unavailable(**kw):
        raise fc.DesktopUnavailable("headless")
    monkeypatch.setattr(fc,"desktop_csv",unavailable)
    seen=[]
    monkeypatch.setattr(fc,"show_report",lambda *a,**kw:seen.append(a) or True)
    monkeypatch.setattr(fc,"terminal_csv",lambda *a,**kw:file)
    assert fc.browse_csv(None)==file
    assert "headless" in seen[0][2]


def test_terminal_browse_directory_and_file(monkeypatch,file,tmp_path):
    folder=tmp_path/"sub"
    folder.mkdir()
    target=folder/"mixed.CSV"
    target.write_text(cm.EXAMPLE)
    (folder/"ignore.txt").write_text("ignored")
    def choose(screen,title,items,**kwargs):
        if str(folder) in title:
            assert not any(i.label=="ignore.txt" for i in items)
            return next(i.key for i in items if i.label=="mixed.CSV")
        return next(i.key for i in items if i.label=="sub/")
    monkeypatch.setattr(fc,"choose",choose)
    assert fc.terminal_csv(None,directory=tmp_path)==target


def test_terminal_manual_path_and_cancel(monkeypatch,file):
    monkeypatch.setattr(fc,"choose",lambda *a,**kw:"path")
    monkeypatch.setattr(fc,"edit_text",lambda *a:str(file))
    assert fc.terminal_csv(None,directory=file.parent)==file
    monkeypatch.setattr(fc,"choose",lambda *a,**kw:None)
    assert fc.terminal_csv(None,directory=file.parent) is None


@pytest.mark.parametrize("remote",[False,True])
def test_import_help_before_selection_and_revisitable(monkeypatch,file,remote):
    seen=[]
    monkeypatch.setattr(cm,"show_report",lambda screen,title,lines,**kw:seen.append((title,lines)) or True)
    answers=iter(["help","url" if remote else "browse"])
    monkeypatch.setattr(cm,"choose",lambda *a,**kw:next(answers))
    monkeypatch.setattr(cm,"browse_csv",lambda *a:file)
    monkeypatch.setattr(cm,"edit_text",lambda *a:"https://example.org/questions.csv")
    value=cm.select_csv_location(None,remote=remote)
    assert value==("https://example.org/questions.csv" if remote else str(file))
    assert seen[0][0]=="Import CSV question source"
    assert seen[1][0]=="CSV choice-import format"
    assert cm.EXAMPLE.splitlines()[0] in seen[1][1]


def test_cancel_intro_does_not_request_path(monkeypatch):
    monkeypatch.setattr(cm,"show_report",lambda *a,**kw:False)
    monkeypatch.setattr(cm,"choose",lambda *a,**kw:pytest.fail("document selector opened"))
    assert cm.select_csv_location(None) is None


def test_native_cancel_returns_to_import_menu(monkeypatch):
    monkeypatch.setattr(cm,"show_report",lambda *a,**kw:True)
    answers=iter(["browse","back"])
    monkeypatch.setattr(cm,"choose",lambda *a,**kw:next(answers))
    monkeypatch.setattr(cm,"browse_csv",lambda *a:None)
    assert cm.select_csv_location(None) is None


def test_cancel_location_never_requests_metadata_or_stages(monkeypatch):
    monkeypatch.setattr(admin_menu,"select_csv_location",lambda *a,**kw:None)
    monkeypatch.setattr(admin_menu,"_csv_metadata",lambda *a:pytest.fail("metadata requested"))
    monkeypatch.setattr(admin_menu.acquisition,"stage_csv_local",lambda *a:pytest.fail("staged"))
    admin_menu.execute(None,None,"admin-stage-local")


def test_admin_selected_file_reaches_staging(monkeypatch,file):
    meta=CSVMetadata("example","1")
    monkeypatch.setattr(admin_menu,"select_csv_location",lambda *a,**kw:str(file))
    monkeypatch.setattr(admin_menu,"_csv_metadata",lambda *a:meta)
    monkeypatch.setattr(admin_menu,"_confirm",lambda *a:True)
    calls=[]
    monkeypatch.setattr(admin_menu.acquisition,"stage_csv_local",lambda *a:calls.append(a) or {})
    monkeypatch.setattr(admin_menu,"candidate_pages",lambda r:[])
    monkeypatch.setattr(admin_menu,"view",lambda *a:None)
    admin_menu.execute(None,"database","admin-stage-local")
    assert calls==[("database",str(file),meta)]


def test_explicit_terminal_browser_option(monkeypatch,file):
    monkeypatch.setattr(cm,"show_report",lambda *a,**kw:True)
    monkeypatch.setattr(cm,"choose",lambda *a,**kw:"terminal")
    monkeypatch.setattr(cm,"terminal_csv",lambda *a:file)
    monkeypatch.setattr(cm,"browse_csv",lambda *a:pytest.fail("desktop launched"))
    assert cm.select_csv_location(None)==str(file)
