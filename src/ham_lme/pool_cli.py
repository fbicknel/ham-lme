"""Command-line pool management."""
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import json
from .terminal_text import safe_text
from .database import connect
from .paths import cache_dir
from .shuffle_audit import audit
from .pool_sync import pull
from .pool_stage import review, commit, discard, baseline
from .candidate_io import checked_path

def configure(parser):
    parser.add_argument("--cache", type=Path, default=cache_dir(), help="Download cache (default: %(default)s)")
    parser.add_argument("--candidate", type=Path)
    commands = parser.add_subparsers(dest="pool_command", required=True)
    fetch = commands.add_parser("pull")
    fetch.add_argument("--classes", default="T,G,E")
    fetch.add_argument("--force", action="store_true")
    mode = fetch.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--commit", action="store_true")
    shuffle = commands.add_parser("shuffle-audit")
    shuffle.add_argument("--commit", action="store_true")
    for name in ("review","commit","discard","status","history","validate"):
        commands.add_parser(name)
    for subcommand in commands.choices.values():
        subcommand.add_argument("--json", action="store_true", help="Machine-readable JSON output")

def execute(args):
    candidate = args.candidate or args.db.with_suffix(args.db.suffix + ".candidate.json")
    command = args.pool_command
    if command == "pull":
        result = pull(args.db, candidate, args.cache,
                      classes=args.classes.upper().split(","), force=args.force,
                      install=args.commit)
    elif command == "shuffle-audit":
        result = audit(args.db, commit=args.commit)
    elif command == "review":
        result = review(candidate)
    elif command == "commit":
        result = {"installed": commit(args.db, candidate)}
    elif command == "discard":
        discard(checked_path(candidate,args.db))
        result = {"pending": False}
    else:
        with closing(connect(args.db)) as db:
            if command == "validate":
                errors = [tuple(r) for r in db.execute("PRAGMA foreign_key_check")]
                integrity = [r[0] for r in db.execute("PRAGMA integrity_check")]
                bad = [r[0] for r in db.execute("SELECT figure_id,checksum,image FROM pool_figure")
                       if sha256(r[2]).hexdigest() != r[1]]
                if errors or integrity != ["ok"] or bad:
                    raise ValueError(f"Database validation failed: {errors}, {integrity}, {bad}")
                result = {"integrity": "ok", "figure_checksums": "ok"}
            else:
                rows = [dict(r) for r in db.execute("""
                    SELECT p.id,p.license_class,p.revision,p.effective_from,p.effective_to,
                           p.source,v.source_checksum,v.installed_at,
                           (SELECT count(*) FROM question q WHERE q.pool_id=p.id AND q.withdrawn=0) AS active,
                           (SELECT count(*) FROM withdrawn_question w WHERE w.pool_id=p.id) AS withdrawn
                    FROM pool p JOIN pool_provenance v ON v.pool_id=p.id
                    WHERE p.license_class IS NOT NULL
                    ORDER BY p.license_class,p.effective_from,p.id
                """)]
                result = {"installed": rows}
                if command == "status":
                    result.update(pending=candidate.exists(), baseline=baseline(db))
    if getattr(args, "json", False):
        print(json.dumps(result, indent=2))
    else:
        print("\n".join(safe_text(line) for line in report_lines(result)))


def report_lines(result, indent=0):
    """Render every report field without JSON syntax or loss of detail."""
    prefix = " " * indent
    lines = []
    for key, value in result.items():
        label = key.replace("_", " ").capitalize()
        if isinstance(value, dict):
            lines.append(f"{prefix}{label}:")
            lines.extend(report_lines(value, indent + 2))
        elif isinstance(value, list):
            if not value:
                lines.append(f"{prefix}{label}: (none)")
            elif all(isinstance(item, dict) for item in value):
                lines.append(f"{prefix}{label}:")
                for index, item in enumerate(value, 1):
                    lines.append(f"{prefix}  [{index}]")
                    lines.extend(report_lines(item, indent + 4))
            else:
                lines.append(f"{prefix}{label}: " + ", ".join(map(str, value)))
        else:
            display = ("yes" if value else "no") if isinstance(value, bool) else value
            lines.append(f"{prefix}{label}: {display if display is not None else '-'}")
    return lines
