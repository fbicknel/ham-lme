"""Local administrator workflows; navigation, not RBAC enforcement."""
from . import catalog_admin as inventory
from . import program_scope as scope
from .pool_ingest import Assignment, assign_source, pending_new_questions, decide_new_question
from .selector import Item, choose
from .form import edit_text
from .admin_reports import source_pages, candidate_pages, view
from . import admin_acquisition as acquisition
from .csv_adapter import CSVMetadata
from .csv_import_menu import select_csv_location


def _notice(screen,message):
    choose(screen,message,[Item("back","Back")],searchable=False)


def _confirm(screen,message):
    return choose(screen,message,[Item("cancel","Cancel"),Item("confirm","Confirm")],
                  initial_key="cancel",searchable=False)=="confirm"


def _program(screen,path,*,title="Select program"):
    rows=inventory.programs(path)
    return choose(screen,title,[Item(p["code"],p["label"],
        f'{p["code"]} | {len(p["qualifications"])} qualifications', opens=True) for p in rows])


def _qualification(screen,path,program):
    rows=next(p["qualifications"] for p in inventory.programs(path) if p["code"]==program)
    if not rows:
        _notice(screen,"No qualifications in this program. Add one first.")
        return None
    return choose(screen,"Select qualification",[Item(q["code"],q["label"],q["code"], opens=True) for q in rows])


def _source(screen,path):
    rows=inventory.sources(path)
    if not rows:
        _notice(screen,"No registered sources")
        return None
    value=choose(screen,"Select source",[Item(str(s["id"]),s["namespace"],
            f'{s["kind"]} | {"divisible" if s["divisible"] else "indivisible"} | {s["publications"]} publications', opens=True)
            for s in rows])
    return int(value) if value is not None else None


def _candidate(screen,path):
    pending=acquisition.candidates(path)
    if not pending:
        _notice(screen,"No staged source candidates")
        return None
    return choose(screen,"Select staged candidate",
        [Item(k,"NCVEC DOCX" if k=="ncvec" else "CSV choice import",v, opens=True) for k,v in pending.items()])


def _csv_metadata(screen):
    namespace=edit_text(screen,"Stable source namespace")
    if namespace is None:
        return None
    revision=edit_text(screen,"Publication revision")
    if revision is None:
        return None
    kind=choose(screen,"Source kind (classification, not proof of authority)",
        [Item("practice","Practice"),Item("official","Official (administrator assertion)"),
         Item("synthetic","Synthetic")],searchable=False)
    if kind is None:
        return None
    divisible=choose(screen,"Source divisibility (fixed at first import)",
        [Item("no","Indivisible (entire source only)"),Item("yes","Divisible")],searchable=False)
    if divisible is None:
        return None
    start=edit_text(screen,"Effective from (YYYY-MM-DD; blank = install date)")
    if start is None:
        return None
    end=edit_text(screen,"Effective to (YYYY-MM-DD; blank = no expiry)")
    if end is None:
        return None
    return CSVMetadata(namespace,revision,kind,divisible=="yes",start.strip() or None,end.strip() or None)


def _acquire(screen,path,action):
    if action=="admin-stage-known":
        sources=acquisition.known_sources()
        namespace=choose(screen,"Known sources",
            [Item(s["namespace"],s["namespace"],s["cycle"]) for s in sources])
        if namespace is not None and _confirm(screen,f"Acquire and stage {namespace}?"):
            report=acquisition.stage_known(path,namespace)
            view(screen,"Staged source — not installed",candidate_pages(report))
        return
    if action in ("admin-stage-local","admin-stage-remote"):
        location=select_csv_location(screen,remote=action=="admin-stage-remote")
        if location is None:
            return
        metadata=_csv_metadata(screen)
        if metadata is None or not _confirm(screen,f"Stage {metadata.namespace} revision {metadata.revision} as {metadata.kind}?"):
            return
        report=(acquisition.stage_csv_local(path,location,metadata) if action=="admin-stage-local"
                else acquisition.stage_csv_remote(path,location,metadata))
        view(screen,"Staged source — not installed",candidate_pages(report))
        return
    kind=_candidate(screen,path)
    if kind is None:
        return
    report,digest=acquisition.reviewed(path,kind)
    proceed=view(screen,"Staged candidate review",candidate_pages(report),
                 continue_label={"admin-commit-candidate":"Continue to installation confirmation",
                                 "admin-discard-candidate":"Continue to discard confirmation"}.get(action))
    if not proceed:
        return
    if action=="admin-commit-candidate" and _confirm(screen,"Install this reviewed candidate?"):
        result=acquisition.commit(path,kind,expected=digest)
        _notice(screen,f"Installed publication IDs: {result['installed']}. Check pending membership decisions.")
    elif action=="admin-discard-candidate" and _confirm(screen,"Discard this reviewed candidate without installing?"):
        acquisition.discard(path,kind,expected=digest)
        _notice(screen,"Candidate discarded")


def execute(screen,path,action):
    if action.startswith("admin-practice-"):
        from .practice_admin_menu import execute as practice_execute
        return practice_execute(screen,path,action)
    if action in ("admin-stage-known","admin-stage-local","admin-stage-remote",
                  "admin-review-candidate","admin-commit-candidate","admin-discard-candidate"):
        return _acquire(screen,path,action)
    if action=="admin-program-create":
        code=edit_text(screen,"Stable program code")
        if code is None:
            return
        label=edit_text(screen,"Program display label")
        if label is None:
            return
        policy=choose(screen,"Qualification selection",
            [Item("single","One qualification"),Item("multi","Allow combined qualifications")],searchable=False)
        if policy is not None and _confirm(screen,f"Create program {label} ({code})?"):
            scope.create_program(path,code,label,multi_qualification=policy=="multi")
            _notice(screen,"Program created. Add qualifications and assign sources before creating Learning examinations.")
    elif action in ("admin-program-rename","admin-program-policy","admin-qualification-add","admin-qualification-rename"):
        code=_program(screen,path,title={
            "admin-qualification-add":"Add qualification | Select parent program",
            "admin-qualification-rename":"Rename qualification | Select parent program",
            "admin-program-rename":"Rename program | Select program",
            "admin-program-policy":"Selection policy | Select program",
        }[action])
        if code is None:
            return
        p=next(p for p in inventory.programs(path) if p["code"]==code)
        if action=="admin-program-policy":
            policy=choose(screen,"Qualification selection",
                [Item("single","One qualification"),Item("multi","Allow combined qualifications")],
                initial_key="multi" if p["multi_qualification"] else "single",searchable=False)
            if policy is not None and _confirm(screen,f"Change selection policy for {p['label']}?"):
                scope.set_multi_qualification(path,code,policy=="multi")
        elif action=="admin-program-rename":
            label=edit_text(screen,"Program display label",p["label"])
            if label is not None and _confirm(screen,f"Rename {p['label']} to {label}?"):
                scope.rename_program(path,code,label)
        elif action=="admin-qualification-add":
            qcode=edit_text(screen,f"Add qualification | Code in {p['label']}")
            if qcode is None:
                return
            label=edit_text(screen,f"Add qualification | Name in {p['label']}")
            if label is not None and _confirm(screen,f"Add {label} ({qcode}) to {p['label']}?"):
                scope.add_qualification(path,code,qcode,label)
                _notice(screen,f"Qualification {label} ({qcode}) added to {p['label']}. Assign a question source before Learning.")
        else:
            qcode=_qualification(screen,path,code)
            if qcode is None:
                return
            q=next(q for q in p["qualifications"] if q["code"]==qcode)
            label=edit_text(screen,"Qualification display label",q["label"])
            if label is not None and _confirm(screen,f"Rename {q['label']} to {label}?"):
                scope.rename_qualification(path,code,qcode,label)
    elif action in ("admin-source-inspect","admin-source-assign"):
        source_id=_source(screen,path)
        if source_id is None:
            return
        source=inventory.source_details(path,source_id)
        if action=="admin-source-inspect":
            view(screen,"Source details — "+source["namespace"],source_pages(source))
            return
        program=_program(screen,path)
        if program is None:
            return
        qualification=_qualification(screen,path,program)
        if qualification is None:
            return
        options=[Item("whole","Entire source")]
        if source["divisible"]:
            options.append(Item("subset","Selected questions",enabled=bool(source["selectable_questions"]), opens=True))
        mode=choose(screen,"Source assignment",options,searchable=False)
        if mode is None:
            return
        selected=None
        if mode=="subset":
            selected=choose(screen,"Select source question identities",
                [Item(q["source_question"],q["source_question"],q["wording"]) for q in source["selectable_questions"]],
                multiple=True)
            if not selected:
                return
            selected=tuple(selected)
        summary="entire source" if selected is None else f"{len(selected)} selected question identities"
        if _confirm(screen,f"Assign {source['namespace']} ({source['kind']}, {summary}) to {program}/{qualification} as local membership?"):
            assign_source(path,source_id,Assignment(program,qualification,questions=selected))
            _notice(screen,"Source assignment saved")
    elif action=="admin-source-review":
        rows=pending_new_questions(path)
        if not rows:
            _notice(screen,"No pending new-question decisions")
            return
        selected=choose(screen,"Pending subset decisions",[
            Item(str(i),r["source_question"],f'{r["program_code"]}/{r["qualification_code"]} | assignment #{r["assignment_id"]}', opens=True)
            for i,r in enumerate(rows)])
        if selected is None:
            return
        row=rows[int(selected)]
        decision=choose(screen,"Decide membership for "+row["source_question"],
            [Item("include","Include"),Item("leave-out","Leave out"),Item("back","Back")],
            initial_key="back",searchable=False)
        if decision in ("include","leave-out") and _confirm(screen,
                f"{decision.title()} {row['source_question']} for {row['program_code']}/{row['qualification_code']}?"):
            decide_new_question(path,row["assignment_id"],row["source_question"],include=decision=="include")
    else:
        raise ValueError("Unknown administration action")
