"""Numeric choice entry for typed terminal presentations.

A comma separates selected display positions, a hyphen separates confidence.
Spaces remain reserved for the existing pause command.
"""
import re
from .answer_formats import ChoiceResponse, SINGLE_CHOICE, validate_confidence


def _positions(text, count, single):
    if re.fullmatch(r"[1-9][0-9]*(?:,[1-9][0-9]*)*",text) is None:
        raise ValueError("Enter numbered choices separated by commas")
    values = tuple(int(p) for p in text.split(","))
    response = ChoiceResponse(values)
    if max(values)>count:
        raise ValueError(f"Choose positions 1 through {count}")
    if single and len(values)!=1:
        raise ValueError("Select exactly one choice")
    return response


def parse_typed_entry(entry, question):
    """Parse complete input without scoring or exposing correct identities."""
    parts = entry.upper().split("-")
    if len(parts)!=2:
        raise ValueError("Enter choice numbers followed by -C, -R, -E or -G")
    response = _positions(parts[0],len(question.choices),question.key.kind==SINGLE_CHOICE)
    return response,validate_confidence(parts[1])


def typed_complete(entry, question):
    try:
        parse_typed_entry(entry,question)
    except ValueError:
        return False
    return True


def typed_character(entry, char, question):
    """Validate each prefix, allowing multi-digit positions and editing."""
    count = len(question.choices)
    single = question.key.kind==SINGLE_CHOICE
    char = char.upper()
    if "-" in entry:
        if entry.endswith("-") and char in ("C","R","E","G"):
            return entry+char,""
        return entry,("Answer complete. Press Enter or edit." if typed_complete(entry,question)
                      else "Invalid confidence. Enter C, R, E or G.")
    if char in (",","-"):
        try:
            response = _positions(entry,count,single)
        except ValueError as exc:
            return entry,str(exc)
        if char=="," and (single or len(response.positions)==count):
            return entry,"No further choices can be selected"
        return entry+char,""
    if len(char)==1 and char in "0123456789":
        previous,_,partial=entry.rpartition(",")
        prefix=partial+char
        used={int(p) for p in previous.split(",")} if previous else set()
        if any(str(n).startswith(prefix) and n not in used for n in range(1,count+1)):
            return entry+char,""
        return entry,f"Choose an unused position from 1 through {count}"
    return entry,"Enter choice numbers, commas, then - and C/R/E/G"
