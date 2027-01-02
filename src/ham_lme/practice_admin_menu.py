"""Administrative Practice authoring; no learner launch from this menu."""
from contextlib import closing
from datetime import date

from . import catalog_admin, practice_definition as definitions, practice_profile
from .catalog import eligible_memberships
from .database import connect
from .form import edit_text
from .selector import Item, choose, show_report


OPTIONS=(("shuffle_questions","Shuffle questions"),
         ("shuffle_answers","Shuffle answers"),
         ("time_limit_seconds","Time limit"))


def _safe(value,limit=240):
    """Render catalog text literally without terminal control characters."""
    return "".join(c if c.isprintable() else " " for c in str(value)[:limit])


def _number(value,maximum,*,optional=False):
    value=value.strip()
    if optional and not value:
        return None
    if not value.isascii() or not value.isdecimal() or len(value)>len(str(maximum)):
        raise ValueError(f"Enter a whole number from 1 to {maximum}")
    n=int(value)
    if not 1<=n<=maximum:
        raise ValueError(f"Enter a whole number from 1 to {maximum}")
    return n


def _number_prompt(screen,title,maximum,*,optional=False):
    while True:
        text=edit_text(screen,title)
        if text is None:
            return False,None
        try:
            return True,_number(text,maximum,optional=optional)
        except ValueError as exc:
            show_report(screen,"Invalid number",[str(exc)])


def _population(path,program,codes,synthetic):
    with closing(connect(path)) as db:
        db.execute("BEGIN")
        members=eligible_memberships(db,program,codes,as_of=date.today().isoformat(),
                                     synthetic=synthetic)
        ids=sorted({qid for values in members.values() for qid in values})
        return ids


def _fixed_items(path,ids):
    with closing(connect(path)) as db:
        db.execute("BEGIN")
        items=[]
        for qid in ids:
            q=db.execute("SELECT official_id,wording FROM question WHERE id=?",(qid,)).fetchone()
            if q is not None:
                items.append(Item(str(qid),f"#{qid} | "+_safe(q["official_id"],80),_safe(q["wording"])))
        return items


def _summary(d):
    flags=[label for key,label in OPTIONS[:2] if d[key]]
    allowed=[label for key,label in OPTIONS if key in d["allow_overrides"]]
    lines=["LOCAL PRACTICE EXAM",f"Name: {_safe(d['label'])}",
           f"Program: {_safe(d['program_code'])}",
           "Qualifications: "+", ".join(_safe(c,160) for c in d["qualifications"]),
           f"Content: {'Synthetic' if d['synthetic'] else 'Genuine'}",
           f"Population: {d['population_kind'].title()} — {d['question_count']} questions",
           f"Time limit: {d['time_limit_seconds']} seconds" if d["time_limit_seconds"] is not None else "Time limit: Untimed",
           "Shuffling: "+(", ".join(flags) or "None"),
           "Learner may override: "+(", ".join(allowed) or "Nothing"),
           "", "Population and question count are locked."]
    if d.get("profile"):
        lines.extend(["","Source-constrained profile (administrator recorded; not provider verified)",
                      "Reference: "+_safe(d["profile"]["reference"],512)])
        lines.extend(f"Source #{source}: {count} questions" for source,count in d["profile"]["source_quotas"])
    elif d["population_kind"]=="fixed":
        lines.extend(["","Fixed revision IDs (in examination order):",
                      ", ".join(str(i) for i in d["fixed_question_ids"])])
    else:
        lines.extend(["","Generated at launch from current eligible revisions;",
                      "uniform selection without replacement, independent of mastery."])
    return lines


def create(screen,path):
    if not show_report(screen,"Create Practice Exam",[
        "Define a local Practice Exam for learners. Practice records correctness, not CREG.",
        "Choose a program, qualifications, population and examination settings.",
        "Fixed populations retain exact revisions; generated populations select current questions at launch.",
        "Only explicitly permitted settings may be overridden by learners.",
        "Definitions are immutable. Create a new definition to change one.",
        "Learners take definitions through the separate Practice Exams menu.",
    ],enter="Continue"):
        return
    programs=catalog_admin.programs(path)
    program=choose(screen,"Practice | Select program",[
        Item(p["code"],_safe(p["label"]),_safe(p["code"]),enabled=bool(p["qualifications"]), opens=True)
        for p in programs])
    if program is None:
        return
    row=next(p for p in programs if p["code"]==program)
    codes=choose(screen,"Practice | Select qualifications",
                 [Item(q["code"],_safe(q["label"]),_safe(q["code"])) for q in row["qualifications"]],
                 multiple=True, searchable=False, continue_label="Source content")
    if not codes:
        return
    content=choose(screen,"Practice | Source content",
                   [Item("genuine","Genuine questions", opens=True),Item("synthetic","Synthetic test questions", opens=True)],
                   searchable=False)
    if content is None:
        return
    synthetic=content=="synthetic"
    ids=_population(path,program,codes,synthetic)
    if not ids:
        show_report(screen,"No eligible questions",["Install and assign an effective question source first."])
        return
    mode=choose(screen,f"Practice | Population ({len(ids)} eligible distinct questions)",
                [Item("generated","Generated","Select a specified count at each launch"),
                 Item("fixed","Fixed","Select exact question revisions", opens=True),
                 Item("profile","Source profile","Enforce recorded source quotas",enabled=len(codes)==1, opens=True)],searchable=False)
    if mode is None:
        return
    fixed=None
    profile=None
    if mode=="profile":
        sources=practice_profile.available(path,program,codes[0],synthetic=synthetic)
        if not sources:
            show_report(screen,"No profile sources",["No effective source is assigned to this qualification."])
            return
        selected=choose(screen,"Practice | Profile sources",[
            Item(str(b["source_id"]),_safe(b["namespace"]),f'Available: {b["available"]}') for b in sources],multiple=True)
        if not selected:
            return
        quotas=[]
        for b in sources:
            if str(b["source_id"]) in selected:
                ok,n=_number_prompt(screen,"Quota | "+_safe(b["namespace"]),min(b["available"],definitions.MAX_QUESTIONS))
                if not ok:
                    return
                quotas.append((b["source_id"],n))
        reference=edit_text(screen,"Practice | Provider blueprint reference")
        if reference is None:
            return
        profile=practice_profile.normalize(quotas,reference)
        count=sum(n for _,n in quotas)
    elif mode=="fixed":
        selected=choose(screen,"Practice | Select fixed revisions",_fixed_items(path,ids),multiple=True)
        if not selected:
            return
        fixed=tuple(int(i) for i in selected)
        if len(fixed)>definitions.MAX_QUESTIONS:
            raise ValueError("Too many fixed questions")
        count=len(fixed)
    else:
        ok,count=_number_prompt(screen,f"Practice | Question count (1–{min(len(ids),definitions.MAX_QUESTIONS)})",
                                min(len(ids),definitions.MAX_QUESTIONS))
        if not ok:
            return
    label=edit_text(screen,"Practice | Examination name")
    if label is None:
        return
    if not definitions._identity(label):
        raise ValueError("Practice name must contain 1–160 printable characters without surrounding whitespace")
    shuffles=choose(screen,"Practice | Default shuffling",
                    [Item(k,label) for k,label in OPTIONS[:2]],multiple=True,searchable=False)
    if shuffles is None:
        return
    ok,seconds=_number_prompt(screen,"Practice | Time limit in seconds (blank = untimed)",
                              definitions.MAX_SECONDS,optional=True)
    if not ok:
        return
    allowed=choose(screen,"Practice | Settings learners may override",
                   [Item(k,label) for k,label in OPTIONS],multiple=True,searchable=False)
    if allowed is None:
        return
    options=dict(synthetic=synthetic,shuffle_questions="shuffle_questions" in shuffles,
                 shuffle_answers="shuffle_answers" in shuffles,time_limit_seconds=seconds,
                 allow_overrides=tuple(allowed))
    summary=dict(options,label=label,program_code=program,qualifications=codes,
                 population_kind="generated" if profile else mode,question_count=count,fixed_question_ids=fixed or (),profile=profile)
    if not show_report(screen,"Review Practice definition",_summary(summary),enter="Continue"):
        return
    if choose(screen,"Create this immutable definition?",
              [Item("cancel","Cancel"),Item("confirm","Create definition")],
              initial_key="cancel",searchable=False)!="confirm":
        return
    if profile:
        options.update(source_quotas=profile["source_quotas"],profile_reference=profile["reference"])
    did=definitions.create_definition(path,program,codes,label,
                                      count=count if fixed is None and not profile else None,fixed_ids=fixed,**options)
    show_report(screen,"Practice definition created",[f"Definition #{did}: "+_safe(label),
                "Saved. Available from the learner Practice Exams menu for this program."])


def inspect(screen,path):
    rows=definitions.list_definitions(path)
    if not rows:
        show_report(screen,"No Practice definitions",["Create a definition under Administration > Practice Exams."])
        return
    initial=None
    while True:
        selected=choose(screen,"Practice | Inspect definition",[
            Item(str(d["id"]),_safe(d["label"]),
                 f'#{d["id"]} | '+_safe(d["program_code"])+f' | {d["population_kind"]} | {d["question_count"]} questions', opens=True)
            for d in rows],initial_key=initial)
        if selected is None:
            return
        initial=selected
        d=definitions.inspect_definition(path,int(selected))
        show_report(screen,f"Practice definition #{selected}",_summary(d))


def execute(screen,path,action):
    if action=="admin-practice-create":
        return create(screen,path)
    if action=="admin-practice-inspect":
        return inspect(screen,path)
    raise ValueError("Unknown Practice administration action")
