"""Persistent Linux/XDG application paths, evaluated at call time."""
import os
from pathlib import Path

def data_dir():
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "ham-lme"

def database_path():
    return data_dir() / "ham-lme.db"

def cache_dir():
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "ham-lme" / "pool-cache"
