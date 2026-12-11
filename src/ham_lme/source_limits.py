"""Defensive limits for generalized source ingestion, not an exchange profile."""
import os
from pathlib import Path
import stat
import unicodedata

MAX_SOURCE_BYTES = 64 * 1024 * 1024
MAX_QUESTIONS = 20000
MAX_CHOICES = 128
MAX_ROWS = 200000
MAX_TEXT_CHARS = 32768
MAX_ID_CHARS = 512
MAX_PHYSICAL_LINE = 512 * 1024
MAX_PHYSICAL_LINES = 400000
MAX_QUESTION_BYTES = 256 * 1024
MAX_NORMALIZED_BYTES = 64 * 1024 * 1024


def text_bytes(value):
    return len(value.encode('utf-8'))


def diagnostic(value):
    """Bound a diagnostic excerpt; never echo an entire malformed field."""
    return repr(value[:120]) + ('…' if len(value)>120 else '')


def check_text(value, name, *, identifier=False):
    """Reject unsafe controls, not legitimate punctuation or ordinary Unicode."""
    if not isinstance(value,str) or not value.strip():
        raise ValueError(f"Invalid {name}")
    limit=MAX_ID_CHARS if identifier else MAX_TEXT_CHARS
    if len(value)>limit:
        raise ValueError(f"{name} exceeds {limit} character limit")
    if identifier and value!=value.strip():
        raise ValueError(f"Invalid {name}: surrounding whitespace")
    # Preserve multiline prose, tabs, CRLF and joiners used in natural-language
    # text. Reject terminal controls, bidi formatting and surrogate codepoints.
    for c in value.replace("\r\n","\n") if not identifier else value:
        category=unicodedata.category(c)
        if category in ("Cc","Cf","Cs","Zl","Zp"):
            if not identifier and c in ("\n","\t","\u200c","\u200d"):
                continue
            raise ValueError(f"Invalid {name}: prohibited control or formatting character U+{ord(c):04X}")


def read_document(document, *, limit=MAX_SOURCE_BYTES, forbidden=()):
    """Read a selected regular file, with descriptor-based size/type checks.

    Resolve explicitly chosen symlinks to their target. Nonblocking open and
    fstat protect against substitution by a FIFO between check and open.
    Local directories and the invoking account are still trusted.
    """
    path=Path(document).resolve()
    if not stat.S_ISREG(path.stat().st_mode):
        raise ValueError("Source document must be a regular file")
    flags=os.O_RDONLY|os.O_NONBLOCK|getattr(os,"O_NOFOLLOW",0)
    fd=os.open(path,flags)
    with os.fdopen(fd,"rb") as stream:
        info=os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("Source document must be a regular file")
        for other in forbidden:
            other=Path(other)
            if path==other.resolve() or (other.exists() and os.path.samestat(info,other.stat())):
                raise ValueError("Source document cannot be the database or candidate")
        if not 0<info.st_size<=limit:
            raise ValueError("Empty or oversized source document")
        raw=stream.read(limit+1)
        if not raw or len(raw)>limit:
            raise ValueError("Empty or oversized source document")
    return raw,path.as_uri()
