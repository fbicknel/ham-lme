import sys
"""Command-line entry point for local examinations."""
import argparse
from .terminal_text import SafeArgumentParser, safe_print
import json
from importlib.metadata import version as package_version
import sqlite3
from . import pool_cli, admin_cli
from pathlib import Path
from .database import migrate, connect, MIGRATIONS
from contextlib import closing
from .synthetic import seed
from .engine import select_questions
from .retention_selection import NoEligibleQuestions
from datetime import datetime, timezone
from .session import create_session, latest_unfinished, list_sessions, review_session, resolve_session, rename_session, archive_session, discard_session, session_status, presentation_options
from .tui import run
from .plan import load_plan
from .mastery import Policy
from .export import export_session
from .config import load_config, initialize_config, config_path
from .paths import database_path

def main(argv=None):
    parser = SafeArgumentParser(prog="ham-lme")
    parser.add_argument("--version", action="version", version="%(prog)s " + package_version("ham-lme"))
    parser.add_argument("--db", type=Path, default=database_path(), help="Database file (default: %(default)s)")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("menu", help="Interactive examination selector")
    commands.add_parser("init")
    group = commands.add_parser("group", help="Examination groups")
    group_commands = group.add_subparsers(dest="group_command", required=True)
    group_create = group_commands.add_parser("create", help="Generate a complete coverage group")
    group_create.add_argument("--name", required=True)
    group_create.add_argument("--questions", type=int, required=True, help="Maximum initial questions per examination")
    group_create.add_argument("--classes", default="T,G,E")
    group_create.add_argument("--coverage", choices=["full","unallocated"], default="full")
    group_create.add_argument("--synthetic", action="store_true")
    group_create.add_argument("--seed", type=int)
    group_mode = group_create.add_mutually_exclusive_group()
    group_mode.add_argument("--adaptive", dest="adaptive", action="store_true", default=True)
    group_mode.add_argument("--conventional", dest="adaptive", action="store_false")
    uninstall = commands.add_parser("uninstall", help="Remove the installed application")
    uninstall.add_argument("--realclean", action="store_true", help="Also permanently remove application data, configuration and cache")
    setup = commands.add_parser("setup", help="Initialize and acquire missing official pools")
    setup.add_argument("--classes", help="Comma-separated T,G,E; prompts if omitted")
    sessions = commands.add_parser("list", aliases=["sessions"], help="List retained examinations")
    sessions.add_argument("--json", action="store_true", help="Machine-readable JSON output")
    sessions.add_argument("--all", action="store_true", help="Include archived examinations")
    sessions.add_argument("--program",help="Filter history by program; omitted means global history")
    program = commands.add_parser("program",help="Inspect or select active Learning program")
    program_commands = program.add_subparsers(dest="program_command",required=True)
    program_commands.add_parser("list")
    program_select = program_commands.add_parser("select")
    program_select.add_argument("code")
    rename = commands.add_parser("rename", help="Rename an examination")
    rename.add_argument("session")
    names = rename.add_mutually_exclusive_group(required=True)
    names.add_argument("--name")
    names.add_argument("--clear", action="store_true")
    for action in ("archive", "restore", "delete"):
        command = commands.add_parser(action)
        command.add_argument("session")
        if action == "delete":
            command.add_argument("--yes", action="store_true", required=True)
    pool_cli.configure(commands.add_parser("pool"))
    admin_cli.configure(commands.add_parser("admin",help="Local administrator operations (not access control)"))
    commands.add_parser("seed-demo")
    demo = commands.add_parser("demo", help="Run isolated five-question mastery and retention walkthrough")
    demo.add_argument("--interactive", action="store_true", help="Advance virtual time and answer due reviews")
    retention = commands.add_parser("retention", help="Show retained review deadlines")
    retention.add_argument("--due", action="store_true", help="Show only due reviews")
    analyze = commands.add_parser("analyze", help="Read-only learning analytics")
    analyze.add_argument("report", choices=["scheduling", "retention", "selection", "calibration", "difficulty", "coverage"])
    analyze.add_argument("--classes", default="T,G,E")
    analyze.add_argument("--synthetic", action="store_true")
    analyze.add_argument("--trials", type=int, default=1000)
    analyze.add_argument("--seed", type=int, default=42)
    analyze.add_argument("--format", choices=["text", "json", "csv"], default="text")
    simulation = commands.add_parser("simulate", help="Isolated virtual-time selection experiment")
    simulation.add_argument("--days", type=int, default=180)
    simulation.add_argument("--population", type=int, default=100)
    simulation.add_argument("--daily", type=int, default=10)
    simulation.add_argument("--seed", type=int, default=42)
    simulation.add_argument("--strategy", choices=["weighted", "uniform", "compare"], default="compare")
    simulation.add_argument("--format", choices=["json", "text"], default="json")
    simulation.add_argument("--validate", action="store_true", help="Compare three study budgets and check accounting invariants")
    simulation.add_argument("--runs", type=int, default=1)
    simulation.add_argument("--alternative-due-weight", type=float)
    simulation.add_argument("--alternative-success-multiplier", type=float)
    simulation.add_argument("--heterogeneous", action="store_true", help="Use three synthetic difficulty cohorts")
    simulation.add_argument("--learner-interval", type=float, default=5.0)
    exam = commands.add_parser("exam")
    exam.add_argument("--name")
    exam.add_argument("--questions",type=int,default=10)
    exam.add_argument("--program",help="Override active program for this examination only")
    scope_args = exam.add_mutually_exclusive_group()
    scope_args.add_argument("--classes",help="Legacy radio qualification codes (T,G,E)")
    scope_args.add_argument("--qualifications",help="Comma-separated exact qualification codes")
    exam.add_argument("--synthetic",action="store_true")
    exam.add_argument("--seed",type=int)
    exam.add_argument("--plan",type=Path)
    exam.add_argument("--weighted", action="store_true", help="Use weighted adaptive selection without coverage priority")
    exam.add_argument("--unseen", action="store_true", help="Select questions not allocated to an examination or answered")
    exam.add_argument("--subset",type=Path,help="Use exact fixed question membership")
    instruction = commands.add_parser("instruction", help="Exchange instructional content")
    instruction_commands = instruction.add_subparsers(dest="instruction_command", required=True)
    instruction_export = instruction_commands.add_parser("export-questions")
    instruction_export.add_argument("output", type=Path)
    instruction_import = instruction_commands.add_parser("import")
    instruction_import.add_argument("source", type=Path)
    instruction_commands.add_parser("list")
    instruction_commands.add_parser("pending-reviews")
    association = instruction_commands.add_parser("resolve-association")
    association.add_argument("revision_id", type=int)
    association.add_argument("old_question_id", type=int)
    association.add_argument("pool_id", type=int)
    decision = association.add_mutually_exclusive_group(required=True)
    decision.add_argument("--target", type=int)
    decision.add_argument("--reject", action="store_true")
    association.add_argument("--reviewer", required=True)
    association.add_argument("--notes", required=True)
    subset = commands.add_parser("save-subset",help="Save initial membership of an examination")
    subset.add_argument("session")
    subset.add_argument("output",type=Path)
    exam.add_argument("--adaptive",action="store_true",help="Enable mastery reinforcement")
    budget = exam.add_mutually_exclusive_group()
    budget.add_argument("--max-mastery-cycles",type=int)
    budget.add_argument("--until-mastered",action="store_true")
    exam.add_argument("--instant",action="store_true",help="Submit complete CREG answers without Enter")
    exam.add_argument("--active-right","--active_right",action="store_true")
    export = commands.add_parser("export")
    export.add_argument("session")
    export.add_argument("--output",type=Path)
    resume = commands.add_parser("resume")
    resume.add_argument("session",nargs="?")
    resume.add_argument("--active-right","--active_right",action="store_true")
    resume.add_argument("--instant",action="store_true")
    review = commands.add_parser("review", help="Review a completed examination")
    review.add_argument("session", nargs="?")
    review.add_argument("--name")
    review.add_argument("--outstanding", action="store_true", help="Review only currently unmastered source questions")
    review.add_argument("--instant", action="store_true")
    review.add_argument("--active-right","--active_right",action="store_true")
    for command in (exam, review):
        command.add_argument('--weak', action='store_true', help='Select weak questions')
        command.add_argument('--due', action='store_true', help='Select due mastered questions')
    for command in (exam, resume, review):
        command.add_argument("--minutes", type=float, help="Active study budget for this invocation")
        command.add_argument("--text-mastery", action="store_true", help="Suppress graphical mastery progress")
        command.add_argument("--show-active-mastery", action=argparse.BooleanOptionalAction, default=None,
                             help="Show or hide individual mastery before answering (default: configuration)")
    args = parser.parse_args(argv)
    try:
        if getattr(args,"minutes",None) is not None:
            from .study_timer import StudyTimer
            StudyTimer(args.minutes,0)
        if args.command == "admin" and args.admin_area == "source" and args.admin_action == "example":
            admin_cli.execute(args)
            return
        if args.command == "demo":
            from .demo import demonstrate
            demonstrate(sys.stdout, interactive=args.interactive)
            return
        if args.command == "simulate":
            from .simulation import simulate, compare, print_comparison, validate, print_validation
            from dataclasses import replace
            from .retention_policy import RetentionPolicy
            if args.runs < 1:
                raise ValueError("Runs must be positive")
            overrides = {k:v for k,v in {"due_weight": args.alternative_due_weight,
                "success_multiplier": args.alternative_success_multiplier}.items() if v is not None}
            if args.validate:
                if overrides or args.strategy != "compare":
                    raise ValueError("Validation requires default policies and compare strategy")
                report = validate(runs=args.runs, seed=args.seed, days=args.days,
                    population=args.population, learner_interval=args.learner_interval, heterogeneous=args.heterogeneous)
                if args.format == "text":
                    print_validation(report, sys.stdout)
                else:
                    print(json.dumps(report, indent=2))
                if not report["passed"]:
                    raise SystemExit(1)
                return
            if args.runs != 1 or overrides or args.format == "text":
                if args.strategy != "compare":
                    raise ValueError("Multiple runs and alternatives require compare strategy")
                alternative = replace(RetentionPolicy(), **overrides) if overrides else None
                report = compare(runs=args.runs, seed=args.seed, alternative=alternative,
                    days=args.days, population=args.population, daily=args.daily,
                    learner_interval=args.learner_interval, heterogeneous=args.heterogeneous)
                if args.format == "text":
                    print_comparison(report, sys.stdout)
                else:
                    print(json.dumps(report, indent=2))
                return
            strategies = ("weighted", "uniform") if args.strategy == "compare" else (args.strategy,)
            for strategy in strategies:
                print(json.dumps(simulate(days=args.days, population=args.population,
                    daily=args.daily, seed=args.seed, strategy=strategy,
                    learner_interval=args.learner_interval, heterogeneous=args.heterogeneous), indent=2))
            return
        if args.command == "uninstall":
            from .uninstall import main as uninstall_main
            uninstall_main(["--realclean"] if args.realclean else [])
            return
        if args.command == "setup":
            from .setup import setup_installation
            setup_installation(args.db, args.classes)
            return
        if args.command in ("init","seed-demo"):
            args.db.parent.mkdir(parents=True,exist_ok=True)
            if args.command == "init":
                safe_print("Applied migrations:",migrate(args.db))
                safe_print("Database:", args.db)
                initialize_config()
                safe_print("Configuration:", config_path())
            else:
                seed(args.db)
                safe_print("Synthetic questions seeded:",args.db)
        else:
            if not args.db.is_file():
                raise ValueError(f"Database does not exist: {args.db}; run ham-lme --db {args.db} init")
            with closing(connect(args.db)) as db:
                version = db.execute("PRAGMA user_version").fetchone()[0]
            if version < len(MIGRATIONS):
                raise ValueError(f"Database upgrade required; run ham-lme --db {args.db} init")
            if version > len(MIGRATIONS):
                raise ValueError("Database schema is newer than this application")
            if args.command in (None, "menu"):
                from .menu import launch
                launch(args.db)
                return
            if args.command == "admin":
                admin_cli.execute(args)
                return
            if args.command == "program":
                from .program_scope import select_program,active_scope
                from .catalog import programs
                if args.program_command=="select":
                    scope=select_program(args.db,args.code)
                    safe_print(f"Active program: {scope.program_code}")
                else:
                    with closing(connect(args.db)) as db:
                        scope=active_scope(db)
                        for p in programs(db):
                            safe_print(f"{'*' if p.code==scope.program_code else ' '} {p.code}: {p.label}")
                return
            if args.command == "group":
                from .learning_context import read_context
                from .program_scope import RADIO
                context=read_context(args.db)
                if context.program_code!=RADIO or not context.multi_qualification:
                    raise ValueError("Radio coverage groups require Amateur radio with combined qualifications enabled")
                from .groups import generate_group, group_details
                gid = generate_group(args.db, args.name, args.questions,
                    args.classes.upper().split(","), coverage=args.coverage,
                    adaptive=args.adaptive, synthetic=args.synthetic, seed=args.seed,
                    mastery_policy=load_config().policy if args.adaptive else None)
                details = group_details(args.db, gid)
                safe_print(f"Group {gid}: {details['name']} — {len(details['session_ids'])} examinations, {len(details['target_ids'])} questions")
                return
            if args.command == "pool":
                pool_cli.execute(args)
                return
            if args.command in ("rename","archive","restore","delete"):
                sid = resolve_session(args.db,args.session)
                if args.command == "rename":
                    rename_session(args.db,sid,args.name)
                elif args.command == "delete":
                    discard_session(args.db,sid)
                else:
                    archive_session(args.db,sid,args.command == "archive")
                safe_print(f"Examination {sid}: {args.command} complete")
                return
            if args.command in ("list", "sessions"):
                rows = list_sessions(args.db,include_archived=args.all)
                if args.program is not None:
                    from .session_scope import session_ids_for_program
                    ids=set(session_ids_for_program(args.db,args.program,include_archived=args.all))
                    rows=[r for r in rows if r["id"] in ids]
                if args.json:
                    print(json.dumps(rows, indent=2))
                    return
                if not rows:
                    safe_print("No retained examinations.")
                    return
                safe_print(f"{'ID':>5}  {'Started (local)':19}  {'Status':10}  {'Population':>10}  {'Answered':>8}  Mastery  Source  Name")
                for row in rows:
                    status = "Completed" if row["completed"] else "Unfinished"
                    if row["archived"]:
                        status = "Archived"
                    mastery = "-" if row["mastered"] is None else f"{row['mastered']}/{row['population']}"
                    safe_print(f"{row['id']:>5}  {row['created']:19}  {status:10}  {row['population']:>10}  {row['answered']:>8}  {mastery:7}  {row['source_session_id'] or '-'}  {row['name'] or '-'}")
                return
            if args.command == "export":
                safe_print(export_session(args.db,resolve_session(args.db,args.session),args.output))
                return
            if args.command == "analyze":
                from .analytics import scheduling, print_scheduling
                if args.report == "coverage":
                    from .coverage import coverage_report, print_coverage
                    print_coverage(coverage_report(args.db, args.classes.upper().split(","), synthetic=args.synthetic), args.format, sys.stdout)
                elif args.report == "calibration":
                    from .calibration import calibration_report, print_calibration
                    print_calibration(calibration_report(args.db, load_config().retention), args.format, sys.stdout)
                elif args.report == "selection":
                    from .selection_analysis import selection_report, print_selection
                    print_selection(selection_report(args.db, trials=args.trials, seed=args.seed), args.format, sys.stdout)
                elif args.report == "difficulty":
                    from .difficulty import difficulty_report, print_difficulty
                    print_difficulty(difficulty_report(args.db), args.format, sys.stdout)
                elif args.report == "retention":
                    from .analytics import retention_report, print_retention
                    print_retention(retention_report(args.db, datetime.now(timezone.utc),
                                    load_config().retention), args.format, sys.stdout)
                else:
                    print_scheduling(scheduling(args.db), args.format, sys.stdout)
                return
            if args.command == "retention":
                from .retention import history
                from .retention_state import reconstruct
                policy = load_config().retention
                at = datetime.now(timezone.utc)
                with closing(connect(args.db)) as db:
                    rows = db.execute("""SELECT DISTINCT q.id, q.official_id
                        FROM question q JOIN exam_question e ON e.question_id=q.id
                        JOIN mastery_event m ON m.session_id=e.session_id AND m.position=e.position
                        WHERE m.status='mastered'""").fetchall()
                    states = [(r, reconstruct(history(db, r["id"]), policy)) for r in rows]
                safe_print("Question  Revision ID  Interval (days)  Retention  Due (UTC)  Status")
                for row, state in sorted(
                        ((r, s) for r, s in states if s is not None),
                        key=lambda pair: pair[1].due_at):
                    due = state.due(at)
                    if args.due and not due:
                        continue
                    safe_print(f"{row['official_id']}  {row['id']}  {state.interval_days:.2f}  "
                          f"{state.estimated_retention(at, policy):.1%}  "
                          f"{state.due_at.isoformat()}  {'due' if due else 'scheduled'}")
                return
            if args.command == "instruction":
                from .instruction_exchange import export_questions, import_article
                from .instruction import list_articles
                if args.instruction_command == "export-questions":
                    export_questions(args.db, args.output)
                    safe_print(f"Questions exported: {args.output}")
                elif args.instruction_command == "import":
                    aid, revision = import_article(args.db, args.source)
                    safe_print(f"Imported article {aid} revision {revision}")
                elif args.instruction_command == "pending-reviews":
                    from .instruction_reconcile import pending_reviews
                    print(json.dumps(pending_reviews(args.db), indent=2))
                elif args.instruction_command == "resolve-association":
                    from .instruction_reconcile import resolve_review
                    resolve_review(args.db, args.revision_id, args.old_question_id,
                                   args.pool_id, target_question_id=args.target,
                                   reviewer=args.reviewer, notes=args.notes)
                    safe_print("Association review recorded")
                else:
                    for article in list_articles(args.db):
                        safe_print(f"{article['article_id']} r{article['revision']} [{article['status']}] {article['title']}")
                return
            if args.command == "save-subset":
                from .subsets import save_subset
                save_subset(args.db, resolve_session(args.db,args.session), args.output)
                safe_print(f"Subset saved: {args.output}")
                return
            if args.command == "exam":
                plan = load_plan(args.plan) if args.plan else None
                policy = plan.mastery if plan else None
                adaptive = args.adaptive or args.until_mastered or args.max_mastery_cycles is not None or policy is not None
                if (args.weak or args.due or args.unseen) and not adaptive:
                    raise ValueError('Focused examinations require --adaptive')
                config = load_config() if adaptive else None
                from .learning_context import read_context,resolve_qualifications
                from .program_scope import RADIO,validate_selection
                from .scoped_learning import create_scoped_session
                context=read_context(args.db,args.program)
                if args.classes is not None and context.program_code!=RADIO:
                    raise ValueError("--classes is radio-only; use --qualifications")
                if adaptive:
                    policy = policy or config.policy
                    if args.until_mastered:
                        policy = Policy(policy.backoff,None)
                    elif args.max_mastery_cycles is not None:
                        if args.max_mastery_cycles<1:
                            raise ValueError("Cycle budget must be positive")
                        policy = Policy(policy.backoff,args.max_mastery_cycles)
                if plan or args.subset:
                    if context.program_code!=RADIO or args.qualifications is not None:
                        raise ValueError("Legacy plans and subsets require the Amateur radio program")
                    if args.subset:
                        if plan or args.weak or args.due or args.unseen or args.synthetic:
                            raise ValueError("Subset cannot be combined with plan, focus or synthetic selection")
                        from .subsets import load_subset
                        questions=load_subset(args.db,args.subset,seed=args.seed)
                        codes=tuple(dict.fromkeys(q.license_class for q in questions))
                    else:
                        codes=plan.classes
                    with closing(connect(args.db)) as db:
                        validate_selection(db,codes,program_code=RADIO)
                    if not args.subset:
                        questions=select_questions(args.db,plan.questions,codes,
                            synthetic=args.synthetic,seed=args.seed,
                            shuffle_questions=plan.randomize_questions,shuffle_answers=plan.randomize_answers,
                            include=plan.include,quotas=plan.quotas,
                            weak=args.weak,due=args.due,unseen=args.unseen,
                            coverage_first=adaptive and not (args.weighted or args.weak or args.due or args.unseen),
                            retention_at=datetime.now(timezone.utc) if adaptive else None,
                            **({'retention_policy':config.retention} if config else {}))
                    wider=select_questions(args.db,None,codes,synthetic=args.synthetic,
                        shuffle_questions=False,shuffle_answers=False) if adaptive and not args.subset else ()
                    sid=create_session(args.db,questions,adaptive=adaptive,mastery_policy=policy if adaptive else None,
                        wider=wider,shuffle_answers=plan.randomize_answers if plan else True,name=args.name)
                else:
                    codes=resolve_qualifications(context,args.classes.upper() if args.classes is not None else args.qualifications)
                    sid=create_scoped_session(args.db,args.questions,codes,program_code=context.program_code,
                        synthetic=args.synthetic,seed=args.seed,adaptive=adaptive,
                        mastery_policy=policy if adaptive else None,name=args.name,
                        weak=args.weak,due=args.due,unseen=args.unseen,
                        coverage_first=adaptive and not (args.weighted or args.weak or args.due or args.unseen),
                        retention_at=datetime.now(timezone.utc) if adaptive else None,
                        **({'retention_policy':config.retention} if config else {}))
            elif args.command == "review":
                sid = review_session(args.db, resolve_session(args.db,args.session) if args.session is not None else None, outstanding=args.outstanding,name=args.name,
                    retention_policy=load_config().retention, weak=args.weak, due=args.due)
            else:
                sid = resolve_session(args.db,args.session) if args.session is not None else latest_unfinished(args.db)
                if session_status(args.db,sid)["archived"]:
                    raise ValueError("Restore archived examination before resuming")
            options = {}
            if args.minutes is not None:
                options["minutes"] = args.minutes
            if args.command in ('exam', 'review'):
                options['new_examination'] = True
            if args.instant:
                options['instant'] = True
            if args.active_right:
                options['active_right'] = True
            if args.text_mastery:
                options['text_mastery'] = True
            if args.show_active_mastery is not None:
                options['show_active_mastery'] = args.show_active_mastery
            elif args.command == "resume":
                saved = presentation_options(args.db, sid)
                if "show_active_mastery" in saved:
                    options["show_active_mastery"] = saved["show_active_mastery"]
            if run(args.db,sid,**options) == 'discarded':
                safe_print(f'Session discarded (examination {sid})')
                return
            safe_print(f"Examination {sid}; resume with: ham-lme --db {args.db} resume {sid}")
    except NoEligibleQuestions as exc:
        safe_print(str(exc))
        return
    except (ValueError, OSError, sqlite3.Error) as exc:
        parser.error(str(exc))

if __name__ == "__main__":
    main()
