"""Shared single-cell box drawing characters for terminal frames."""
from dataclasses import dataclass
import locale


@dataclass(frozen=True)
class BoxGlyphs:
    tl: str
    tr: str
    bl: str
    br: str
    horizontal: str
    vertical: str
    right_branch: str
    left_branch: str
    top_branch: str
    bottom_branch: str
    cross: str


UNICODE = BoxGlyphs(*"┌┐└┘─│├┤┬┴┼")
ASCII = BoxGlyphs(*"++++-|+++++")


def box_glyphs(screen):
    """Use ASCII when the terminal encoding cannot represent the line set."""
    encoding = getattr(screen, "encoding", None)
    if not isinstance(encoding, str) or not encoding:
        encoding = locale.getpreferredencoding(False)
    try:
        "┌┐└┘─│├┤┬┴┼".encode(encoding)
    except (UnicodeError, LookupError):
        return ASCII
    return UNICODE
