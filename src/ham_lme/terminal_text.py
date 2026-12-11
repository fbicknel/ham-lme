"""Presentation-only neutralization of untrusted terminal text.

Preserve source data and selection keys. A single-line display never permits
control characters, format controls, surrogates or Unicode line separators.
Multiline prose explicitly allows LF; CRLF and tabs render as ordinary spacing.
"""
import argparse
from builtins import print as _print
import textwrap
import unicodedata


def safe_text(value, *, multiline=False):
    value=str(value)
    if multiline:
        value=value.replace("\r\n","\n")
    return "".join(c if c=="\n" and multiline or
                   unicodedata.category(c) not in ("Cc","Cf","Cs","Zl","Zp")
                   else " " for c in value)


def cell_width(c):
    if unicodedata.category(c) in ("Mn","Me"):
        return 0
    return 2 if unicodedata.east_asian_width(c) in ("W","F") else 1


def columns(value):
    return sum(map(cell_width,value))


def clip(value,width):
    """Clip visible text to a conservative terminal-cell budget."""
    if width<=0:
        return ""
    result=[]
    used=0
    for c in safe_text(value):
        n=cell_width(c)
        if used+n>width:
            break
        if not result and n==0:
            continue
        result.append(c)
        used+=n
    return "".join(result)


def pad(value,width):
    visible=clip(value,width)
    return visible+" "*max(0,width-columns(visible))


def wrap(value,width,**options):
    """Wrap sanitized prose; additionally split wide-character runs by cells."""
    width=max(1,width)
    result=[]
    for paragraph in safe_text(value,multiline=True).split("\n"):
        for line in textwrap.wrap(paragraph,width=width,**options) or [""]:
            while columns(line)>width:
                prefix=clip(line,width)
                if not prefix:  # A double-width glyph on a one-column terminal.
                    result.append("?")
                    line=line[1:]
                else:
                    result.append(prefix)
                    line=line[len(prefix):]
            result.append(line)
    return result


def write(screen,y,x,text,width,*attrs):
    """Last-mile protection for dynamic curses writes."""
    visible=clip(text,width)
    if visible:
        screen.addnstr(y,x,visible,len(visible),*attrs)


def safe_print(*values,**kwargs):
    """Human-readable CLI output; never use for structured serialization."""
    _print(*(safe_text(v) for v in values),**kwargs)


class SafeArgumentParser(argparse.ArgumentParser):
    def error(self,message):
        super().error(safe_text(message))
