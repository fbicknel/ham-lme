from ham_lme import menu


def test_subset_menu_cancel(monkeypatch):
    monkeypatch.setattr(menu,"prompt",lambda *a: None)
    assert menu.subset_exam(None,None) is None


def test_subset_menu_start(monkeypatch):
    questions = [object()]
    monkeypatch.setattr(menu,"prompt",lambda *a: "subset.json")
    monkeypatch.setattr(menu,"load_subset",lambda *a: questions)
    monkeypatch.setattr(menu,"choose",lambda *a: "conventional")
    monkeypatch.setattr(menu,"edit_form",lambda *a: ("start",dict(name="Study",
        instant=True,active_right=False,show_active_mastery=False)))
    def create(path, population, **kwargs):
        assert population == questions
        assert kwargs["name"] == "Study"
        return 42
    monkeypatch.setattr(menu,"create_session",create)
    assert menu.subset_exam(None,None)[0] == 42


def test_export_subset_menu(monkeypatch):
    monkeypatch.setattr(menu,"list_sessions",lambda *a,**kw: [
        dict(id=3,name="Study",population=5)])
    monkeypatch.setattr(menu,"choose",lambda *a: "3")
    monkeypatch.setattr(menu,"prompt",lambda *a: "study.json")
    calls = []
    monkeypatch.setattr(menu,"save_subset",lambda path,sid,output: calls.append((sid,str(output))))
    menu.export_subset(None,None)
    assert calls == [(3,"study.json")]
