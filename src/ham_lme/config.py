"""Persistent user defaults for examinations."""
from dataclasses import dataclass
from pathlib import Path
import os
import warnings
from importlib.resources import files
import yaml
from .mastery import Policy
from .retention_policy import RetentionPolicy

@dataclass(frozen=True)
class Config:
    policy: Policy = Policy()
    idle_timeout_seconds: int = 120
    retention: RetentionPolicy = RetentionPolicy()
    show_active_mastery: bool = False

def config_path():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "ham-lme" / "config.yaml"

def load_config(path=None):
    path = Path(path) if path is not None else config_path()
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Config()
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid configuration YAML: {exc}") from exc
    if data is None:
        return Config()
    if not isinstance(data, dict) or set(data) - {"mastery", "timing", "retention", "show_active_mastery"}:
        raise ValueError("Unsupported configuration fields")
    settings = data.get("mastery")
    if settings is None:
        settings = {}
    if not isinstance(settings, dict) or set(settings) - {"outstanding_percent", "backoff", "max_cycles"}:
        raise ValueError("Unsupported mastery configuration fields")
    if "outstanding_percent" in settings:
        warnings.warn("mastery.outstanding_percent is deprecated and ignored", FutureWarning, stacklevel=2)
    backoff = settings.get("backoff", [1, 2, 4, 8])
    cycles = settings.get("max_cycles", 2)
    if not isinstance(backoff, list) or not backoff or any(type(n) is not int or n < 1 for n in backoff):
        raise ValueError("backoff must contain positive integers")
    if cycles is not None and (type(cycles) is not int or cycles < 1):
        raise ValueError("max_cycles must be positive or null")
    timing = data.get("timing") or {}
    if not isinstance(timing, dict) or set(timing) - {"idle_timeout_seconds"}:
        raise ValueError("Unsupported timing configuration fields")
    idle = timing.get("idle_timeout_seconds", 120)
    if type(idle) is not int or not 0 <= idle <= 86400:
        raise ValueError("idle_timeout_seconds must be an integer from 0 to 86400")
    retention = data.get("retention", {})
    if retention is None:
        retention = {}
    if not isinstance(retention, dict) or set(retention) - set(vars(RetentionPolicy())):
        raise ValueError("Unsupported retention configuration fields")
    show_active_mastery = data.get("show_active_mastery", False)
    if type(show_active_mastery) is not bool:
        raise ValueError("show_active_mastery must be true or false")
    return Config(Policy(tuple(backoff), cycles), idle, RetentionPolicy(**retention),
                  show_active_mastery)


def initialize_config(path=None):
    """Install commented defaults only when no configuration exists."""
    path = Path(path) if path is not None else config_path()
    template = files("ham_lme").joinpath("config.example.yaml").read_text(encoding="utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(template)
    except FileExistsError:
        return False
    return True
