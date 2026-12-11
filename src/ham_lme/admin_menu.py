"""Local administrator workflows; navigation, not RBAC enforcement."""
from . import catalog_admin as inventory
from . import program_scope as scope
from .pool_ingest import Assignment, assign_source, pending_new_questions, decide_new_question
from .selector import Item, choose
from .form import edit_text
from .pool_cli import report_lines


def _notice(screen,message):
    choose(screen,message,[Item("back","Back")],searchable=False)


def _confirm(screen,message):
    return choose(screen,message,[Item("cancel","Cancel"),Item("confirm","Confirm")],
                  initial_key="cancel",searchable=False)=="confirm"


def _program(screen,path):
    rows=inventory.programs(path)
    return choose(screen,"Select program",[Item(p["code"],p["label"],p["code"]) for p in rows])


def _qualification(screen,path,program):
    rows=next(p["qualifications"] for p in inventory.programs(path) if p["code"]==program)
    if not rows:
        _notice(screen,"No qualifications in this program. Add one first.")
        return None
    return choose(screen,"Select qualification",[Item(q["code"],q["label"],q["code"]) for q in rows])


def _source(screen,path):
    rows=inventory.sources(path)
    if not rows:
        _notice(screen,"No registered sources")
        return None
    value=choose(screen,"Select source",[Item(str(s["id"]),s["namespace"],
            f'{s["kind"]} | {"divisible" if s["divisible"] else "indivisible"} | {s["publications"]} publications')
            for s in rows])
    return int(value) if value is not None else None


def execute(screen,path,action):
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
        code=_program(screen,path)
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
            qcode=edit_text(screen,"Stable qualification code")
            if qcode is None:
                return
            label=edit_text(screen,"Qualification display label")
            if label is not None and _confirm(screen,f"Add {label} ({qcode}) to {p['label']}?"):
                scope.add_qualification(path,code,qcode,label)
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
            _notice(screen,"\n".join(report_lines({k:v for k,v in source.items() if k!="selectable_questions"})))
            return
        program=_program(screen,path)
        if program is None:
            return
        qualification=_qualification(screen,path,program)
        if qualification is None:
            return
        options=[Item("whole","Entire source")]
        if source["divisible"]:
            options.append(Item("subset","Selected questions",enabled=bool(source["selectable_questions"])))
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
            Item(str(i),r["source_question"],f'{r["program_code"]}/{r["qualification_code"]} | assignment #{r["assignment_id"]}')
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
