"""Administrator command namespace; deliberately not an authorization boundary."""
import json
from pathlib import Path
from . import admin_acquisition as acquisition
from .csv_adapter import CSVMetadata
from . import catalog_admin as inventory
from . import program_scope as scope
from .pool_ingest import Assignment, assign_source, pending_new_questions, decide_new_question


def configure(parser):
    commands=parser.add_subparsers(dest="admin_area",required=True)
    program=commands.add_parser("program").add_subparsers(dest="admin_action",required=True)
    program.add_parser("list")
    create=program.add_parser("create")
    create.add_argument("code")
    create.add_argument("label")
    create.add_argument("--multi-qualification",action="store_true")
    rename=program.add_parser("rename")
    rename.add_argument("code")
    rename.add_argument("label")
    policy=program.add_parser("policy")
    policy.add_argument("code")
    policy.add_argument("mode",choices=("single","multi"))
    qualification=commands.add_parser("qualification").add_subparsers(dest="admin_action",required=True)
    for action in ("add","rename"):
        command=qualification.add_parser(action)
        command.add_argument("program")
        command.add_argument("code")
        command.add_argument("label")
    source=commands.add_parser("source").add_subparsers(dest="admin_action",required=True)
    source.add_parser("list")
    inspect=source.add_parser("inspect")
    inspect.add_argument("source_id",type=int)
    assignment=source.add_parser("assign")
    assignment.add_argument("source_id",type=int)
    assignment.add_argument("program")
    assignment.add_argument("qualification")
    mode=assignment.add_mutually_exclusive_group(required=True)
    mode.add_argument("--whole",action="store_true")
    mode.add_argument("--question",action="append",help="Stable source question identity; repeat for a subset")
    source.add_parser("example",help="Write a four-question demonstration CSV to standard output (no database needed)")
    source.add_parser("known")
    source.add_parser("candidates")
    known=source.add_parser("stage-known")
    known.add_argument("namespace")
    known.add_argument("--cache",type=Path)
    known.add_argument("--force",action="store_true",help="Refresh download cache, never replace pending candidate")
    for action,location in (("stage-local","document"),("stage-remote","url")):
        stage=source.add_parser(action)
        stage.add_argument(location)
        stage.add_argument("--namespace",required=True)
        stage.add_argument("--revision",required=True)
        stage.add_argument("--kind",choices=("practice","official","synthetic"),default="practice")
        stage.add_argument("--divisible",action="store_true")
        stage.add_argument("--effective-from")
        stage.add_argument("--effective-to")
    for action in ("review","commit","discard"):
        candidate=source.add_parser(action)
        candidate.add_argument("kind",choices=acquisition.KINDS)
    source.add_parser("pending")
    decision=source.add_parser("decide")
    decision.add_argument("assignment_id",type=int)
    decision.add_argument("source_question")
    decision.add_argument("decision",choices=("include","leave-out"))


def execute(args):
    area,action,path=args.admin_area,args.admin_action,args.db
    if area=="source" and action=="example":
        from importlib.resources import files
        print(files("ham_lme").joinpath("example-math.csv").read_text(encoding="utf-8"),end="")
        return
    if area=="program":
        if action=="list":
            result=inventory.programs(path)
        elif action=="create":
            scope.create_program(path,args.code,args.label,multi_qualification=args.multi_qualification)
            result={"created":args.code}
        elif action=="rename":
            scope.rename_program(path,args.code,args.label)
            result={"renamed":args.code}
        else:
            scope.set_multi_qualification(path,args.code,args.mode=="multi")
            result={"program":args.code,"multi_qualification":args.mode=="multi"}
    elif area=="qualification":
        if action=="add":
            scope.add_qualification(path,args.program,args.code,args.label)
        else:
            scope.rename_qualification(path,args.program,args.code,args.label)
        result={"program":args.program,"qualification":args.code,"action":action}
    elif area=="source":
        if action=="list":
            result=inventory.sources(path)
        elif action=="inspect":
            result=inventory.source_details(path,args.source_id)
        elif action=="assign":
            result={"assignment_id":assign_source(path,args.source_id,Assignment(
                args.program,args.qualification,questions=None if args.whole else tuple(args.question)))}
        elif action=="pending":
            result=pending_new_questions(path)
        elif action=="known":
            result=acquisition.known_sources()
        elif action=="candidates":
            result=acquisition.candidates(path)
        elif action=="stage-known":
            result=acquisition.stage_known(path,args.namespace,cache=args.cache,force=args.force)
        elif action in ("stage-local","stage-remote"):
            metadata=CSVMetadata(args.namespace,args.revision,args.kind,args.divisible,
                                 args.effective_from,args.effective_to)
            result=(acquisition.stage_csv_local(path,args.document,metadata) if action=="stage-local"
                    else acquisition.stage_csv_remote(path,args.url,metadata))
        elif action in ("review","commit","discard"):
            result=getattr(acquisition,action)(path,args.kind)
        else:
            decide_new_question(path,args.assignment_id,args.source_question,include=args.decision=="include")
            result={"assignment_id":args.assignment_id,"source_question":args.source_question,"decision":args.decision}
    else:
        raise ValueError("Unknown administration area")
    print(json.dumps(result,indent=2))
