import pytest
from ham_lme.subset_library import library_dir, member_path, members, rename_member, delete_member


def test_library_lifecycle(tmp_path):
    db = tmp_path/"study.db"
    library_dir(db).mkdir()
    member_path(db,"SSB").write_text("{}")
    assert members(db) == ["SSB"]
    rename_member(db,"SSB","Band plans")
    assert members(db) == ["Band plans"]
    delete_member(db,"Band plans")
    assert members(db) == []


def test_library_isolation(tmp_path):
    assert library_dir(tmp_path/"a.db") != library_dir(tmp_path/"b.db")
    for name in ("../escape","/absolute","", ".hidden"):
        with pytest.raises(ValueError):
            member_path(tmp_path/"a.db",name)


def test_rename_no_overwrite(tmp_path):
    db = tmp_path/"study.db"
    library_dir(db).mkdir()
    member_path(db,"A").write_text("a")
    member_path(db,"B").write_text("b")
    with pytest.raises(FileExistsError):
        rename_member(db,"A","B")
    assert member_path(db,"A").read_text() == "a"
    assert member_path(db,"B").read_text() == "b"
