"""Repeatable first-run setup without replacing staged updates."""
from contextlib import closing
from datetime import date
from types import SimpleNamespace
from shlex import quote
from .database import connect, migrate
from .config import initialize_config, config_path
from .paths import cache_dir
from . import pool_cli
from .pool_sync import pull

def setup_installation(path, classes=None):
    if classes is None:
        try:
            classes = input("License classes (T, G, E; comma-separated) [T,G,E]: ").strip() or "T,G,E"
        except EOFError:
            raise ValueError("Use setup --classes T,G,E for noninteractive setup") from None
    selected = tuple(c.strip().upper() for c in classes.split(","))
    if not selected or len(set(selected)) != len(selected) or not set(selected) <= set("TGE"):
        raise ValueError("Select valid, distinct license classes: T,G,E")
    path.parent.mkdir(parents=True, exist_ok=True)
    print("Applied migrations:", migrate(path))
    initialize_config()
    print("Database:", path)
    print("Configuration:", config_path())
    candidate = path.with_suffix(path.suffix + ".candidate.json")
    def missing_classes():
        today = date.today().isoformat()
        with closing(connect(path)) as db:
            available = {r[0] for r in db.execute("""
                SELECT p.license_class FROM pool p
                WHERE p.synthetic=0 AND p.effective_from<=? AND p.effective_to>=?
                AND EXISTS (SELECT 1 FROM question q WHERE q.pool_id=p.id AND q.withdrawn=0)
            """, (today, today))}
        return tuple(c for c in selected if c not in available)
    missing = missing_classes()
    if missing:
        if candidate.exists():
            raise ValueError("A staged pool update exists; review, commit or discard it before setup")
        print("Acquiring pools:", ",".join(missing))
        pull(path, candidate, cache_dir(), classes=missing, install=True)
        if missing_classes():
            raise ValueError("No current official pool available for: " + ",".join(missing_classes()))
    else:
        print("Selected official pools already installed.")
    pool_cli.execute(SimpleNamespace(db=path, candidate=candidate, pool_command="validate"))
    print("Setup complete. Start studying:")
    print(f"ham-lme --db {quote(str(path))} exam --adaptive --classes {','.join(selected)} --questions 10 --instant")
