"""Optional desktop file chooser and dependency-free terminal fallback."""
from pathlib import Path
import os
import shutil
import subprocess

from .selector import Item, choose, show_report
from .form import edit_text


class DesktopUnavailable(Exception):
    """No usable graphical file chooser; terminal navigation is available."""


def desktop_csv(*, directory=None):
    """Use the installed desktop dialog, not a shell or a new GUI dependency.

    None means user cancellation, not backend unavailability.
    """
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        raise DesktopUnavailable("No graphical display is available")
    start = str(Path(directory or Path.cwd()).resolve()) + os.sep
    kde = "KDE" in os.environ.get("XDG_CURRENT_DESKTOP","").upper()
    for name in (("kdialog","zenity") if kde else ("zenity","kdialog")):
        executable = shutil.which(name)
        if not executable:
            continue
        if name == "zenity":
            args = [executable,"--file-selection","--title=Select a CSV question document",
                    "--filename="+start,"--file-filter=CSV documents | *.csv *.CSV",
                    "--file-filter=All files | *"]
        else:
            args = [executable,"--getopenfilename",start,"CSV documents (*.csv *.CSV)",
                    "--title","Select a CSV question document"]
        try:
            # Only fixed chooser executables and argument vectors; never a shell.
            result = subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                                    stdin=subprocess.DEVNULL,check=False)
        except OSError:
            continue
        if result.returncode == 1:
            # Desktop dialogs may emit toolkit warnings even when cancelled.
            # Do not mistake cancellation for permission to open another dialog.
            return None
        if result.returncode != 0:
            continue
        value = os.fsdecode(result.stdout)
        # Remove only the chooser's output terminator, not filename spaces.
        if value.endswith("\n"):
            value = value[:-1]
        if not value:
            return None
        return Path(value)
    raise DesktopUnavailable("No usable Zenity or KDialog file chooser")


def validate_document(value):
    """Validate a local path without reading or modifying its contents."""
    if not value:
        raise ValueError("Select a CSV document")
    path = Path(value).expanduser().resolve()
    if not path.is_file():
        raise ValueError("Choose an existing regular file")
    return path


def terminal_csv(screen, *, directory=None):
    """Browse directories with the ordinary searchable terminal selector."""
    current = Path(directory or Path.cwd()).resolve()
    while True:
        try:
            entries = sorted(current.iterdir(),key=lambda p:(not p.is_dir(),p.name.casefold(),p.name))
        except OSError as exc:
            show_report(screen,"Cannot open directory",[str(current),str(exc)])
            return None
        items = [Item("parent",".. (parent directory)",enabled=current.parent!=current),
                 Item("path","Enter a path manually")]
        paths = {}
        for p in entries:
            is_dir = p.is_dir()
            if not is_dir and (p.suffix.lower()!=".csv" or not p.is_file()):
                continue
            key = f"entry:{len(paths)}"
            paths[key] = (p,is_dir)
            items.append(Item(key,p.name+("/" if is_dir else ""),"Directory" if is_dir else "CSV document"))
        items.append(Item("back","Back"))
        key = choose(screen,"Browse CSV | "+str(current),items)
        if key in (None,"back"):
            return None
        if key=="parent":
            current = current.parent
            continue
        if key=="path":
            value = edit_text(screen,"CSV file or directory",str(current)+os.sep)
            if value is None:
                continue
            p = Path(value).expanduser()
            if not p.is_absolute():
                p = current/p
            if p.is_dir():
                current = p.resolve()
                continue
        else:
            p,is_dir = paths[key]
            if is_dir:
                current = p.resolve()
                continue
        try:
            return validate_document(p)
        except (ValueError,OSError) as exc:
            show_report(screen,"Invalid document",[str(exc)])


def browse_csv(screen, *, directory=None):
    try:
        value = desktop_csv(directory=directory)
    except DesktopUnavailable as exc:
        if not show_report(screen,"Desktop file chooser unavailable",
                           [str(exc),"Use the terminal file browser instead."],enter="Browse"):
            return None
        return terminal_csv(screen,directory=directory)
    # A native cancellation must not trigger a second dialog.
    if value is None:
        return None
    try:
        return validate_document(value)
    except (ValueError,OSError) as exc:
        show_report(screen,"Invalid document",[str(exc)])
        return None
