"""Command-line entry point for local examinations."""
import argparse
import sqlite3
from . import pool_cli
from pathlib import Path
from .database import migrate
from .synthetic import seed
from .engine import select_questions
from .session import create_session, latest_unfinished
from .tui import run
from .plan import load_plan
from .export import export_session

def main(argv=None):
    parser = argparse.ArgumentParser(prog="ham-lme")
    parser.add_argument("--db", type=Path, default=Path("data/ham-lme.db"))
    commands = parser.add_subparsers(dest="command",required=True)
    commands.add_parser("init")
    pool_cli.configure(commands.add_parser("pool"))
    commands.add_parser("seed-demo")
    exam = commands.add_parser("exam")
    exam.add_argument("--questions",type=int,default=10)
    exam.add_argument("--classes",default="T,G,E")
    exam.add_argument("--synthetic",action="store_true")
    exam.add_argument("--seed",type=int)
    exam.add_argument("--plan",type=Path)
    exam.add_argument("--instant",action="store_true",help="Submit complete CREG answers without Enter")
    exam.add_argument("--active-right","--active_right",action="store_true")
    export = commands.add_parser("export")
    export.add_argument("session",type=int)
    export.add_argument("--output",type=Path)
    resume = commands.add_parser("resume")
    resume.add_argument("session",type=int,nargs="?")
    resume.add_argument("--active-right","--active_right",action="store_true")
    resume.add_argument("--instant",action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command in ("init","seed-demo"):
            args.db.parent.mkdir(parents=True,exist_ok=True)
            if args.command == "init":
                print("Applied migrations:",migrate(args.db))
            else:
                seed(args.db)
                print("Synthetic questions seeded:",args.db)
        else:
            if not args.db.is_file():
                raise ValueError("Database does not exist; initialize it first")
            if args.command == "pool":
                pool_cli.execute(args)
                return
            if args.command == "export":
                print(export_session(args.db,args.session,args.output))
                return
            if args.command == "exam":
                plan = load_plan(args.plan) if args.plan else None
                questions = select_questions(args.db,plan.questions if plan else args.questions,
                    plan.classes if plan else args.classes.upper().split(","),
                    synthetic=args.synthetic,seed=args.seed,
                    shuffle_questions=plan.randomize_questions if plan else True,
                    shuffle_answers=plan.randomize_answers if plan else True,
                    include=plan.include if plan else (), quotas=plan.quotas if plan else None)
                sid = create_session(args.db,questions)
            else:
                sid = args.session if args.session is not None else latest_unfinished(args.db)
            options = {}
            if args.instant:
                options['instant'] = True
            if args.active_right:
                options['active_right'] = True
            if run(args.db,sid,**options) == 'discarded':
                print(f'Session {sid} discarded')
                return
            print(f"Session {sid}; resume with: ham-lme --db {args.db} resume {sid}")
    except (ValueError, OSError, sqlite3.Error) as exc:
        parser.error(str(exc))

if __name__ == "__main__":
    main()
