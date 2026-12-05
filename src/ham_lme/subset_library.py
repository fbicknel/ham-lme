"""Managed subset files, scoped to the selected database directory and name."""
from pathlib import Path
import re


def library_dir(db_path):
    path = Path(db_path).resolve()
    return path.parent / (path.name + ".subsets")


def member_path(db_path, name):
    if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,79}",name) or name.endswith((" ",".")):
        raise ValueError("Use a subset name of 1–80 letters, digits, spaces, dots, underscores or hyphens")
    return library_dir(db_path) / (name+".json")


def members(db_path):
    return sorted((p.stem for p in library_dir(db_path).glob("*.json")
                   if p.is_file() and not p.is_symlink()),key=str.casefold)


def rename_member(db_path, old, new):
    source,target = member_path(db_path,old),member_path(db_path,new)
    if source.is_symlink() or not source.is_file():
        raise ValueError("Subset not found")
    if source == target:
        return
    # Exclusive hard link prevents overwriting an existing target.
    target.hardlink_to(source)
    source.unlink()


def delete_member(db_path,name):
    source = member_path(db_path,name)
    if source.is_symlink() or not source.is_file():
        raise ValueError("Subset not found")
    source.unlink()
