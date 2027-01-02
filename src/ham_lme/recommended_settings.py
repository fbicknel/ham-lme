"""Local Recommended Learning preferences, independent of mastery policy."""
import os
from pathlib import Path
import tempfile

from .config import config_path
from .recommended import Coverage

INTERVALS = (4, 6, 8, 10)


def interval_path():
    return config_path().with_name("recommended-interval")


def start_coverage(path=None):
    """Read once on a fresh start. Resume uses the segment's saved Coverage."""
    target = interval_path() if path is None else Path(path)
    try:
        with target.open("rb") as stream:
            raw = stream.read(16)
    except FileNotFoundError:
        return Coverage()
    for interval in INTERVALS:
        value = str(interval).encode("ascii")
        if raw in (value, value + b"\n"):
            return Coverage(interval)
    raise ValueError("Invalid recommended-interval preference. Expected 4, 6, 8 or 10.")


def save_interval(interval, path=None):
    if type(interval) is not int or interval not in INTERVALS:
        raise ValueError("Unsupported Recommended Learning interval")
    target = interval_path() if path is None else Path(path)
    start_coverage(target)  # Refuse to overwrite a malformed existing preference.
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".recommended-", dir=target.parent)
    try:
        with os.fdopen(fd, "w", encoding="ascii") as stream:
            stream.write(f"{interval}\n")
        os.replace(temporary, target)
    finally:
        Path(temporary).unlink(missing_ok=True)
