"""Program-aware Learning navigation and radio compatibility actions."""
import curses
import sqlite3
from pathlib import Path
from .subsets import save_subset, load_subset
from .subset_library import library_dir, member_path, members, rename_member, delete_member
from contextlib import closing
from datetime import date, datetime, timezone
from types import SimpleNamespace
from .database import connect
from .retention_selection import focused_ids
from .session import review_population
from .selector import Item, MenuPanel, choose
from .appearance_menu import edit_appearance, settings_panel
from .appearance import menu_appearance
from .menu_navigation import MenuNavigation, collect_steps
from .form import Field, edit_form, edit_text
from .session import (list_sessions, create_session, review_session,
                      rename_session, archive_session, discard_session, presentation_options)
from .engine import select_questions
from .learning_context import read_context as active_context
from . import focus
from .program_scope import RADIO, validate_selection
from .catalog import eligible_memberships
from .scoped_learning import create_scoped_session
from .program_menu import edit_settings, settings_panel as program_settings_panel
from .config import load_config
from .tui import run
from .study_timer import StudyTimer
from .menu_commands import QuitApplication
from .terminal_policy import interactive_wrapper

_SAVED = object()

POOLS = (Item("T", "Technician"), Item("G", "General"), Item("E", "Amateur Extra"))


def picker_items(rows, operation):
    return [Item(str(r["id"]), r["name"] or "(unnamed)",
                 f'#{r["id"]} | {r["created"]} | {r["answered"]} answered | ' +
                 (f'{r["mastered"]}/{r["population"]} mastered'
                  if r["mastered"] is not None else f'{r["population"]} questions'))
            for r in rows if not r["archived"] and
            bool(r["completed"]) == (operation == "review")]


def grouped_picker(path, rows, operation):
    from .groups import list_groups, group_details, group_progress
    from dataclasses import replace
    items = picker_items(rows, operation)
    by_id = {r["id"]: r for r in rows}
    families = {}
    for item in items:
        sid = int(item.key)
        root = sid
        seen = {sid}
        while by_id[root].get("source_session_id") in by_id:
            parent = by_id[root]["source_session_id"]
            if parent in seen:
                break
            seen.add(parent)
            root = parent
        families.setdefault(root, []).append(item)
    family_items = {}
    for root, members in families.items():
        original = next((i for i in members if i.key == str(root)), None)
        reviews = [i for i in members if i.key != str(root)]
        if not reviews:
            family_items[root] = members
            continue
        key = f"lineage:{root}"
        label = by_id[root]["name"] or f"Examination #{root}"
        header = Item(key, label, f"#{root} | {len(reviews)} eligible reviews", folded=True)
        children = ([original] if original else []) + reviews
        family_items[root] = [header, *(replace(i, parent=key,
            label=("Original: " if i.key == str(root) else "Review: ") + i.label) for i in children)]
    items = [i for members in family_items.values() for i in members]
    by_key = {i.key: i for i in items}
    result = []
    assigned = set()
    for group in list_groups(path, include_archived=True):
        keys = [key for sid in group_details(path, group["id"])["session_ids"] for key in (f"lineage:{sid}" if f"lineage:{sid}" in by_key else str(sid),) if key in by_key]
        assigned.update(keys)
        if not keys or group["archived_at"]:
            continue
        key = f"group:{group['id']}"
        progress = group_progress(path, group["id"])
        result.append(Item(key, group["name"],
                           f"{progress['completed']}/{progress['members']} completed",
                           folded=bool(group["folded"])))
        for k in keys:
            result.append(replace(by_key[k], parent=key))
            children = [i for i in items if i.parent == k]
            result.extend(children)
            assigned.update(i.key for i in children)
    result.extend(i for i in items if i.key not in assigned)
    return result


def prompt(screen, title, default=""):
    return edit_text(screen, title, default)


def study_options(value):
    if not value.strip():
        return {}
    try:
        minutes = float(value)
        StudyTimer(minutes, 0)
    except ValueError as exc:
        raise ValueError('Study minutes must be blank or finite and positive') from exc
    return {'minutes': minutes}


def validate_study(values):
    try:
        study_options(values.get('minutes', ''))
    except ValueError as exc:
        return str(exc)
    return None


def focus_items(db, questions, at, policy, *, review=False):
    ids = [q.id for q in questions]
    weak = len(focused_ids(db, ids, at, policy, weak=True))
    due = len(focused_ids(db, ids, at, policy, due=True))
    total = len(set(ids))
    items = [Item("all" if review else "adaptive",
                  "Entire original population" if review else "Standard adaptive examination",
                  str(total), bool(total), opens=True)]
    if not review:
        items.append(Item("conventional", "Conventional examination", str(total), bool(total), opens=True))
    items.extend(Item(key, label, str(count), bool(count), opens=True) for key, label, count in
                 (("weak", "Weak questions", weak), ("due", "Due retention reviews", due),
                  ("both", "Weak and due questions", weak + due)))
    return items


def choose_at(screen, title, items, previous=None, **kwargs):
    """Reopen a selector at its prior stable key, if one exists."""
    if previous is not None:
        kwargs["initial_key"] = previous
    return choose(screen, title, items, **kwargs)


def new_exam(screen, path, *, pools=None, coverage=False, saved_result=None, context=None, guided=False):
    saved = focus.latest(path, context) if guided else None
    scope = pools
    config = at = population = None
    fields = None
    day = date.today().isoformat()

    def pick_pools(earlier, previous):
        if context is None:
            return choose(screen, "Select question pools", POOLS, multiple=True, continue_label="Select examination type",
                          selected=previous if previous is not None else tuple(p.key for p in POOLS), searchable=False) or None
        codes = tuple(q.code for q in context.qualifications)
        if codes:
            with closing(connect(path)) as db:
                memberships = eligible_memberships(db,context.program_code,codes,as_of=day)
            items = tuple(Item(q.code,q.label,str(len(memberships[q.code])),
                               bool(memberships[q.code]), opens=not context.multi_qualification) for q in context.qualifications)
        else:
            items = ()
        enabled = tuple(i.key for i in items if i.enabled)
        if not enabled:
            choose(screen,f"No currently eligible questions for {context.label}. Install and assign an effective question source.",
                   [Item("back","Back")],searchable=False)
            return None
        if previous is None and saved:
            previous = tuple(c for c in saved.codes if c in enabled) or None
        if context.multi_qualification:
            return choose(screen,"Select qualifications",items,multiple=True,
                          continue_label="Choose focus" if guided else "Select examination type",
                          selected=previous if previous is not None else enabled,searchable=False) or None
        selected = choose(screen,"Select qualification",items,
                          initial_key=previous[0] if previous else None,searchable=False)
        return (selected,) if selected is not None else None

    def pick_mode(earlier, previous):
        nonlocal scope, config, at, population
        scope = pools if pools is not None else earlier[0]
        config = load_config()
        at = datetime.now(timezone.utc)
        if context is None:
            population = select_questions(path,None,scope,shuffle_questions=False,shuffle_answers=False)
        with closing(connect(path)) as db:
            if context is not None:
                validate_selection(db,scope,program_code=context.program_code)
                memberships = eligible_memberships(db,context.program_code,scope,as_of=day)
                population = [SimpleNamespace(id=qid) for qid in sorted({i for ids in memberships.values() for i in ids})]
                if not population:
                    choose(screen,"No currently eligible questions in this selection.",
                           [Item("back","Back")],searchable=False)
                    return None
            if guided:
                items = focus.choices(db, (q.id for q in population), at, config.retention)
            else:
                items = focus_items(db, population, at, config.retention)
        if guided:
            initial = previous or (saved.mode if saved else None)
            return choose_at(screen, "Focus | " + ", ".join(scope), items, initial, searchable=False)
        if context is not None and not coverage:
            items.append(Item("recommended", "Recommended Learning", "New, weak and due questions"))
        if coverage:
            items = [i for i in items if i.key in ("weak", "due", "both")]
            if not any(i.enabled for i in items):
                choose(screen, "No weak questions or due retention reviews in this scope. "
                       "Unseen questions are not weak or due. To study unseen questions, "
                       "choose New examination > Configure examination > Standard adaptive examination.",
                       [Item("back", "Back")], searchable=False)
                return None
        return choose_at(screen, "Study options" if coverage else "Select examination type", items, previous, searchable=False)

    def configure(earlier, previous):
        nonlocal fields
        if guided or earlier[-1] == "recommended":
            return "start", {}
        if fields is None:
            fields = [Field("name", "Name (optional)", ""),
                      Field("count", "Number of questions", "10"),
                      Field("minutes", "Study minutes (blank = unlimited)", ""),
                      Field("instant", "Instant answers", True),
                      Field("active_right", "Active question on right", False),
                      Field("show_active_mastery", "Show active mastery", config.show_active_mastery)]
        def validate(values):
            count = values["count"]
            if not count.isdecimal() or int(count) < 1:
                return "Question count must be positive"
            return validate_study(values)
        return edit_form(screen, "New examination", fields, validate)

    steps = (pick_mode, configure) if pools is not None else (pick_pools, pick_mode, configure)
    result = collect_steps(*steps)
    if result is None:
        return None
    mode, (action, values) = result[-2:]
    if guided or mode == "recommended":
        from .recommended_settings import start_coverage
        options = dict(instant=True, active_right=False, show_active_mastery=config.show_active_mastery)
        sid = create_scoped_session(path, None, scope, program_code=context.program_code,
            as_of=day, adaptive=True, mastery_policy=config.policy, retention_policy=config.retention,
            recommended_interval=start_coverage().interval if mode == "recommended" else None,
            learning_focus=mode if guided else None, presentation_options=options)
        return sid, dict(new_examination=True, **options)
    name, count = (values[k] for k in ("name", "count"))
    options = {k: values[k] for k in ("instant", "active_right", "show_active_mastery")}
    adaptive = mode != "conventional"
    selection = dict(retention_at=at if adaptive else None,retention_policy=config.retention,
                     coverage_first=mode=="adaptive",weak=mode in ("weak","both"),due=mode in ("due","both"))
    kwargs = {"name":name.strip() or None,"presentation_options":options}
    if context is not None:
        sid = create_scoped_session(path,int(count),scope,program_code=context.program_code,
            as_of=day,adaptive=adaptive,mastery_policy=config.policy if adaptive else None,
            **selection,**kwargs)
    else:
        questions = select_questions(path,int(count),scope,**selection)
        if adaptive:
            kwargs.update(adaptive=True,mastery_policy=config.policy,wider=population)
        sid = create_session(path,questions,**kwargs)
    return saved_result if action == "save" else (sid, dict(new_examination=True, **options,
        **study_options(values.get("minutes", ""))))

def coverage_percent(count, total):
    """Display whole percentages without rounding incomplete coverage to 100."""
    if not total:
        return "n/a"
    percent = (100 * count + total // 2) // total
    return f"{min(99, percent) if count < total else 100}%"


def show_coverage(screen, path, *, context=None):
    if context is not None:
        return show_program_coverage(screen,path,context)
    from .coverage import coverage_report
    initial = None
    while True:
        report = coverage_report(path)
        if not report["population"]:
            choose(screen, "No currently eligible official questions in this database. "
                   f"Database: {path}. Check the installed pools and their effective dates "
                   "with ham-lme pool status, using the same database.",
                   [Item("back", "Back")], searchable=False)
            return None
        items = []
        for label, row in [("Total", report), *report["classes"].items()]:
            total = row["population"]
            practiced = coverage_percent(row["answered"], total)
            allocated = coverage_percent(row["allocated"], total)
            items.append(Item(label, f"{label}: Practiced: {practiced} | Exam coverage: {allocated}", enabled=bool(total), opens=True))
        selected = choose_at(screen, "Repertoire coverage", items, initial, searchable=False)
        if selected is None:
            return None
        initial = selected
        pools = tuple(k for k, row in report["classes"].items() if row["population"] and (selected == "Total" or selected == k))
        if not pools:
            return None
        result = new_exam(screen, path, pools=pools, coverage=True, saved_result=_SAVED)
        if result is _SAVED:
            return None
        if result is not None:
            return result


def show_program_coverage(screen,path,context):
    from .coverage import scoped_coverage_report
    codes = tuple(q.code for q in context.qualifications)
    labels = {q.code:q.label for q in context.qualifications}
    initial = None
    while True:
        report = scoped_coverage_report(path,context.program_code,codes) if codes else None
        if not report or not report["population"]:
            choose(screen, f"No currently eligible questions for {context.label}. Database: {path}. "
                   "Check installed sources, qualification assignments and effective dates.",
                   [Item("back","Back")],searchable=False)
            return None
        available = tuple(c for c in codes if report["qualifications"][c]["population"])
        def item(key,label,row,enabled):
            return Item(key,f"{label}: Practiced: {coverage_percent(row['answered'],row['population'])} | "
                        f"Exam coverage: {coverage_percent(row['allocated'],row['population'])}",enabled=enabled, opens=True)
        items = [item("total","Total",report,context.multi_qualification or len(available)==1)]
        items += [item("qualification:"+c,labels[c],report["qualifications"][c],c in available) for c in codes]
        selected = choose_at(screen,f"{context.label} | Repertoire coverage",items,initial,searchable=False)
        if selected is None:
            return None
        initial = selected
        pools = available if selected=="total" else (selected.removeprefix("qualification:"),)
        result = new_exam(screen,path,pools=pools,coverage=True,saved_result=_SAVED,context=context)
        if result is _SAVED:
            return None
        if result is not None:
            return result


def new_group(screen, path):
    from .groups import generate_group, group_details

    def pick_pools(earlier, previous):
        return choose(screen, "Select group question pools", POOLS, multiple=True, continue_label="Group coverage",
                      selected=previous if previous is not None else tuple(p.key for p in POOLS), searchable=False) or None

    def pick_coverage(earlier, previous):
        return choose_at(screen, "Group coverage", [
            Item("full", "Entire repertoire", opens=True), Item("unallocated", "Unexamined questions only", opens=True)], previous, searchable=False)

    def pick_mode(earlier, previous):
        return choose_at(screen, "Group examination type", [
            Item("adaptive", "Adaptive"), Item("conventional", "Conventional")], previous, searchable=False)

    result = collect_steps(
        pick_pools, pick_coverage, pick_mode,
        lambda earlier, previous: prompt(screen, "Group name", previous or "") or None,
        lambda earlier, previous: prompt(screen, "Maximum questions per examination", previous or "50"),
    )
    if result is None:
        return
    pools, coverage, mode, name, maximum = result
    if not maximum.isdecimal() or int(maximum) < 1:
        raise ValueError("Maximum questions must be positive")
    gid = generate_group(path, name, int(maximum), pools, coverage=coverage,
                         adaptive=mode == "adaptive",
                         mastery_policy=load_config().policy if mode == "adaptive" else None)
    details = group_details(path, gid)
    choose(screen, f"Saved {len(details['session_ids'])} examinations, {len(details['target_ids'])} questions",
           [Item("back", "Back")], searchable=False)

def manage_groups(screen, path):
    from .groups import list_groups
    initial = None
    while True:
        groups = list_groups(path, include_archived=True)
        if not groups:
            choose(screen, "No examination groups", [Item("back", "Back")], searchable=False)
            return None
        key = choose(screen, "Manage examination groups", [
            Item(str(g["id"]), g["name"], "Archived" if g["archived_at"] else "", opens=True)
            for g in groups], initial_key=initial)
        if key is None:
            return None
        initial = key
        gid = int(key)
        result = manage_group_actions(screen, path, gid)
        if result is not None:
            return result


def manage_group_actions(screen, path, gid):
    from .groups import group_details
    initial = None
    while True:
        group = group_details(path, gid)
        members = {r["id"]: r for r in list_sessions(path, include_archived=True)}
        rows = [members[sid] for sid in group["session_ids"] if sid in members]
        unfinished = [r for r in rows if not r["completed"] and not r["archived"]]
        action = choose_at(screen, group["name"], [
            Item("next", "Resume next unfinished examination", enabled=bool(unfinished) and not group["archived_at"]),
            Item("members", "View members", f"{sum(bool(r['completed']) for r in rows)}/{len(rows)} completed", opens=True),
            Item("results", "Collective progress and results", opens=True),
            Item("verify", "Verify group allocation", opens=True),
            Item("repair", "Repair missing allocations", enabled=not group["archived_at"]),
            Item("rename", "Rename group"),
            Item("restore" if group["archived_at"] else "archive",
                 "Restore group" if group["archived_at"] else "Archive group"),
            Item("back", "Back")], initial, navigation=True)
        if action in (None, "back"):
            return None
        initial = action
        try:
            result = execute_group_action(screen, path, gid, group, rows, unfinished, action)
            if result is not None:
                return result
            if action in ("archive", "restore"):
                initial = "restore" if action == "archive" else "archive"
        except (ValueError, OSError, sqlite3.Error) as exc:
            choose(screen, "Error: " + str(exc), [Item("back", "Back")], searchable=False)


def execute_group_action(screen, path, gid, group, rows, unfinished, action):
    from .groups import rename_group, archive_group, group_progress, verify_group, repair_group
    if action == "next":
        minutes = prompt(screen, "Study minutes (blank = unlimited)")
        if minutes is not None:
            sid = unfinished[0]["id"]
            return sid, dict(presentation_options(path, sid), **study_options(minutes))
    elif action == "members":
        choose(screen, group["name"], [
            Item(str(r["id"]), r["name"] or "(unnamed)",
                 "Archived" if r["archived"] else "Completed" if r["completed"] else "Unfinished")
            for r in rows] or [Item("back", "Back")], searchable=bool(rows))
    elif action == "repair":
        result = collect_steps(
            lambda earlier, previous: prompt(screen, "Maximum questions per repair examination", previous or "50"),
            lambda earlier, previous: choose_at(screen, "Repair examination mode", [
                Item("adaptive", "Adaptive"), Item("conventional", "Conventional")], previous, searchable=False),
        )
        if result is not None:
            maximum, mode = result
            if not maximum.isdecimal() or int(maximum) < 1:
                raise ValueError("Maximum questions must be positive")
            created = repair_group(path, gid, int(maximum),
                adaptive=mode == "adaptive", mastery_policy=load_config().policy)
            choose(screen, "Allocation repair", [
                Item("back", f"{len(created)} repair examinations created")], searchable=False)
    elif action == "verify":
        report = verify_group(path, gid)
        items = [Item("summary", "Allocation valid" if report["valid"] else "Allocation discrepancies",
                      f"{report['allocated']}/{report['target']} target revisions allocated")]
        for kind in ("missing", "unexpected", "duplicates"):
            for qid in report[kind]:
                detail = (", ".join(map(str, report[kind][qid]))
                          if kind == "duplicates" else "")
                items.append(Item(f"{kind}:{qid}", f"{kind.title()} revision {qid}", detail))
        choose(screen, group["name"] + " | Allocation verification", items)
    elif action == "results":
        report = group_progress(path, gid)
        accuracy = "n/a" if report["accuracy"] is None else f"{report['accuracy']:.1%}"
        choose(screen, group["name"] + " | Collective results", [
            Item("completed", "Examinations completed", f"{report['completed']}/{report['members']}"),
            Item("archived", "Archived members", str(report["archived"])),
            Item("allocated", "Target allocated", f"{report['allocated']}/{report['target']}"),
            Item("practiced", "Target practiced in group", f"{report['practiced']}/{report['target']}"),
            Item("mastered", "Target mastered (all examinations)", f"{report['globally_mastered']}/{report['target']}"),
            Item("accuracy", "Group attempt accuracy (includes fillers)", f"{report['correct']}/{report['attempts']} ({accuracy})")], searchable=False)
    elif action == "rename":
        name = prompt(screen, "Group name", group["name"])
        if name is not None:
            rename_group(path, gid, name)
    elif action in ("archive", "restore"):
        archive_group(path, gid, action == "archive")
    return None


# Stable menu keys are independent of visible labels.
NAVIGATION_MENUS = {
    "main": ("ham-lme | Main Menu", (
        Item("new", "New examination >", "Create or load an examination"),
        Item("resume", "Resume examination", "Continue unfinished examination", opens=True),
        Item("review", "Review examination", "Create from completed examination", opens=True),
        Item("inspect-results", "Inspect completed examinations", "Read-only results and answers", opens=True),
        Item("coverage", "Repertoire coverage", "Allocated and practiced questions", opens=True),
        Item("management", "Manage >", "Organize examinations, groups and subsets"),
        Item("settings", "Settings >", "Customize menu appearance"),
        Item("quit", "Quit", "Exit ham-lme"),
    )),
    "administration": ("Administration", (
        Item("admin-programs", "Programs >", "Create and configure program identities"),
        Item("admin-qualifications", "Qualifications >", "Manage qualification identities"),
        Item("admin-sources", "Sources >", "Inspect and assign acquired sources"),
        Item("admin-practice", "Practice Exams >", "Define local practice examinations"),
        Item("back", "Back"),
    )),
    "practice": ("Practice Exams", (
        Item("practice-take","Take Practice Exam","Choose an administrator-defined examination", opens=True),
        Item("practice-resume","Resume Practice Exam","Continue a retained sitting", opens=True),
        Item("practice-results","Practice Exam results","Inspect completed or expired sittings", opens=True),
        Item("practice-review","Review Practice answers","Inspect incorrect, unanswered or all questions", opens=True),
        Item("practice-manage","Manage Practice sittings","Archive, restore or discard retained sittings", opens=True),
        Item("back","Back"),
    )),
    "admin-practice": ("Administration | Practice Exams", (
        Item("admin-practice-create", "Create Practice Exam definition", opens=True),
        Item("admin-practice-inspect", "Inspect Practice Exam definitions", opens=True),
        Item("back", "Back"),
    )),
    "admin-programs": ("Administration | Programs", (
        Item("admin-program-create", "Create program"),
        Item("admin-program-rename", "Rename program", opens=True),
        Item("admin-program-policy", "Qualification selection policy", opens=True),
        Item("back", "Back"),
    )),
    "admin-qualifications": ("Administration | Qualifications", (
        Item("admin-qualification-add", "Add qualification", opens=True),
        Item("admin-qualification-rename", "Rename qualification", opens=True),
        Item("back", "Back"),
    )),
    "admin-acquisition": ("Administration | Acquisition", (
        Item("admin-stage-known","Acquire known NCVEC source", opens=True),
        Item("admin-stage-local","Stage local CSV document", opens=True),
        Item("admin-stage-remote","Stage remote HTTPS CSV document", opens=True),
        Item("admin-review-candidate","Review staged candidate", opens=True),
        Item("admin-commit-candidate","Install staged candidate", opens=True),
        Item("admin-discard-candidate","Discard staged candidate", opens=True),
        Item("back","Back"),
    )),
    "admin-sources": ("Administration | Sources", (
        Item("admin-acquisition", "Acquire and review sources >", "Stage, inspect, install or discard"),
        Item("admin-source-inspect", "Inspect source", opens=True),
        Item("admin-source-assign", "Assign source to qualification", opens=True),
        Item("admin-source-review", "Resolve new-question membership", opens=True),
        Item("back", "Back"),
    )),
    "new": ("New examination", (
        Item("configure", "Configure examination", "Choose pools, mode and options", opens=True),
        Item("subset", "Start fixed subset", "Load a subset JSON file"),
        Item("start-managed", "Start managed subset", "Select from the subset library", opens=True),
        Item("back", "Back"),
    )),
    "management": ("Manage", (
        Item("manage", "Examinations", "Rename, archive, restore or delete", opens=True),
        Item("coverage-groups", "Coverage groups >", "Create or manage examination groups"),
        Item("library", "Subset library >", "Save and maintain fixed question populations"),
        Item("back", "Back"),
    )),
    "coverage-groups": ("Coverage groups", (
        Item("new-group", "Create coverage group", "Save a complete set of examinations", opens=True),
        Item("groups", "Manage examination groups", "Resume next, rename or archive", opens=True),
        Item("back", "Back"),
    )),
    "library": ("Subset library", (
        Item("save-subset", "Export fixed subset", "Save original membership to a JSON file", opens=True),
        Item("save-managed", "Save examination as subset", "Add to the managed library", opens=True),
        Item("rename-managed", "Rename subset", "Rename a managed subset", opens=True),
        Item("delete-managed", "Delete subset", "Remove a managed subset", opens=True),
        Item("back", "Back"),
    )),
}


def managed_subset_action(screen, path, action):
    if action == "save-managed":
        return export_subset(screen, path, managed=True)
    initial = None
    while True:
        names = members(path)
        if not names:
            choose(screen, "No managed subsets", [Item("back", "Back")], searchable=False)
            return None
        name = choose_at(screen, "Select subset", [Item(n, n, opens=action == "start-managed") for n in names], initial)
        if name is None:
            return None
        initial = name
        if action == "start-managed":
            result = subset_exam(screen, path, str(member_path(path, name)), saved_result=_SAVED)
            if result is _SAVED:
                return None
            if result is not None:
                return result
        elif action == "rename-managed":
            new = prompt(screen, "New subset name", name)
            if new:
                rename_member(path, name, new)
                return None
        elif action == "delete-managed":
            confirmation = prompt(screen, f"Delete {name}? Type DELETE")
            if confirmation == "DELETE":
                delete_member(path, name)
                return None


def execute_action(screen, path, action, *, context=None):
    """Dispatch a leaf action; the caller retains the navigation context."""
    actions = {
        "configure": new_exam, "subset": subset_exam,
        "coverage": show_coverage, "manage": manage,
        "new-group": new_group, "groups": manage_groups,
        "save-subset": export_subset,
    }
    if action in ("learn", "focus") and context is not None:
        if action == "learn":
            saved = focus.latest(path, context)
            if saved and saved.resumable:
                return saved.sid, presentation_options(path, saved.sid)
        return new_exam(screen, path, context=context, guided=True)
    if action=="inspect-results":
        return inspect_completed(screen,path)
    if action.startswith("practice-"):
        from .practice_menu import execute
        return execute(screen,path,action,context=context)
    if action.startswith("admin-"):
        from .admin_menu import execute
        return execute(screen,path,action)
    if action == "settings":
        title, items = navigation_menu("main",context)
        ancestors = (MenuPanel(title,items,"settings"),)
        return edit_settings(screen,path,ancestors=ancestors) if context is not None else edit_appearance(screen,ancestors=ancestors)
    if context is not None:
        if action=="configure":
            return new_exam(screen,path,context=context)
        if action=="coverage":
            return show_coverage(screen,path,context=context)
        if action in ("subset","start-managed","new-group") and (
                context.program_code!=RADIO or not context.multi_qualification):
            raise ValueError("Radio-specific creation requires Amateur radio with combined qualifications enabled")
    if action in actions:
        return actions[action](screen, path)
    if action in ("start-managed", "save-managed", "rename-managed", "delete-managed"):
        return managed_subset_action(screen, path, action)
    if action not in ("resume", "review"):
        raise ValueError(f"Unknown menu action: {action}")
    return select_existing_exam(screen, path, action)


def select_existing_exam(screen, path, action):
    """Keep the picker and its folds while backing out of review/resume setup."""
    from dataclasses import replace
    from .groups import fold_group
    items = grouped_picker(path, list_sessions(path, include_archived=True), action)
    if not items:
        choose(screen, "No eligible examinations", [Item("back", "Back")], searchable=False)
        return None

    if not any(i.parent is not None for i in items):
        items = [replace(i, opens=True) for i in items]

    def folded(key, value):
        for n, item in enumerate(items):
            if item.key == key:
                items[n] = replace(item, folded=value)
                break
        if key.startswith("group:"):
            fold_group(path, int(key.split(":")[1]), value)

    initial = None
    while True:
        chosen = choose_at(screen, action.title() + " examination", items, initial, on_fold=folded)
        if chosen is None:
            return None
        initial = chosen
        sid = chosen
        if sid.startswith("group:"):
            sid = next(i.key for i in items if i.parent == sid)
        if sid.startswith("lineage:"):
            history = [i for i in items if i.parent == sid]
            history_initial = None
            while True:
                leaf = choose_at(screen, "Examination history", history, history_initial)
                if leaf is None:
                    break
                history_initial = leaf
                result = prepare_existing_exam(screen, path, action, int(leaf))
                if result is not None:
                    return result
        else:
            result = prepare_existing_exam(screen, path, action, int(sid))
            if result is not None:
                return result


def prepare_existing_exam(screen, path, action, sid):
    if action == "resume":
        minutes = prompt(screen, "Study minutes (blank = unlimited)")
        if minutes is None:
            return None
        return sid, dict(presentation_options(path, sid), **study_options(minutes))
    config = load_config()
    at = datetime.now(timezone.utc)
    with closing(connect(path)) as db:
        population, _ = review_population(db, sid)
        items = focus_items(db, population, at, config.retention, review=True)
    result = collect_steps(
        lambda earlier, previous: choose_at(screen, "Review population", items, previous, searchable=False),
        lambda earlier, previous: prompt(screen, "Study minutes (blank = unlimited)"),
    )
    if result is None:
        return None
    mode, minutes = result
    budget = study_options(minutes)
    new_id = review_session(path, sid, weak=mode in ("weak", "both"),
                            due=mode in ("due", "both"), retention_at=at,
                            retention_policy=config.retention, name=None)
    return new_id, {"instant": True, "new_examination": True, **budget}


def navigation_menu(name,context):
    title,items = NAVIGATION_MENUS[name]
    if context is None:
        return title,items
    from dataclasses import replace
    if name=="main":
        title += " | "+context.label
        items = tuple(replace(i,detail="Program, appearance and Recommended Learning") if i.key=="settings" else i for i in items)
        items = (*items[:-1],
                 Item("learn", "Learn", "Continue or choose a focus", shortcut="L"),
                 Item("focus", "Focus", "Choose qualifications and what to study", opens=True, shortcut="F"),
                 Item("practice", "Practice Exams >", "Take, resume or inspect Practice Exams", shortcut="P"),
                 Item("administration", "Administration >", "Manage programs, qualifications, sources and Practice Exams"),
                 items[-1])
    if name=="new":
        items = tuple(replace(i,detail="Choose qualifications, mode and options") if i.key=="configure" else
                      replace(i,detail="Amateur radio fixed subset",enabled=context.program_code==RADIO and context.multi_qualification)
                      if i.key in ("subset","start-managed") else i for i in items)
    if name=="coverage-groups":
        items = tuple(replace(i,detail="Amateur radio coverage groups",
                              enabled=context.program_code==RADIO and context.multi_qualification)
                      if i.key=="new-group" else i for i in items)
    return title,items


def select_action(screen, path, navigation=None):
    navigation = navigation if navigation is not None else MenuNavigation()
    while True:
        context = active_context(path)
        title, items = navigation_menu(navigation.current,context)
        if context is not None and navigation.current == "main":
            from dataclasses import replace
            saved = focus.latest(path, context)
            if saved:
                status = "Continue" if saved.resumable else "Last focus"
                items = tuple(replace(i, label=f"Learn | {saved.label}", detail=f"{status} #{saved.sid}")
                              if i.key == "learn" else i for i in items)
        ancestors = []
        for name, selected_child in zip(navigation.path, navigation.path[1:]):
            parent_title, parent_items = navigation_menu(name,context)
            ancestors.append(MenuPanel(parent_title, parent_items, selected_child))
        parent_panel = ancestors[-1] if ancestors else None
        children = {}
        for item in items:
            if item.key in NAVIGATION_MENUS:
                child_title, child_items = navigation_menu(item.key,context)
                child_key = navigation.positions.get((*navigation.path, item.key))
                children[item.key] = MenuPanel(child_title, child_items, child_key)
            elif item.key == "settings":
                children[item.key] = program_settings_panel(context) if context is not None else settings_panel(menu_appearance())
        action = choose(screen, title, items, navigation=True,
                        initial_key=navigation.selected, parent_panel=parent_panel,
                        child_panels=children, ancestor_panels=tuple(ancestors))
        if action in (None, "back"):
            if not navigation.back():
                return None
            continue
        if action == "quit":
            return None
        if action in NAVIGATION_MENUS:
            navigation.enter(action)
            continue
        navigation.remember(action)
        try:
            result = execute_action(screen,path,action,context=context) if context is not None else execute_action(screen,path,action)
            if result is not None:
                return result
        except (ValueError, OSError, sqlite3.Error) as exc:
            choose(screen, "Error: " + str(exc), [Item("back", "Back")], searchable=False)


def launch(path):
    """Exit selector curses context before entering examination curses context."""
    navigation = MenuNavigation()
    while True:
        try:
            result = interactive_wrapper(select_action, path, navigation)
        except QuitApplication:
            return
        if result is None:
            return
        sid, options = result
        try:
            if options.get("practice"):
                from .practice_menu import run as run_practice
                interactive_wrapper(run_practice,path,sid,options.get("resumed",False))
            else:
                run(path, sid, menu=True, **options)
        except QuitApplication:
            return
        except (ValueError, OSError, sqlite3.Error) as exc:
            interactive_wrapper(choose, "Error: " + str(exc), [Item("back", "Back")], searchable=False)


def inspect_completed(screen,path):
    from .results_menu import show
    initial=None
    while True:
        rows=[r for r in list_sessions(path,include_archived=True) if r["completed"]]
        items=[Item(str(r["id"]),r["name"] or "(unnamed)",
                    f'#{r["id"]} | '+("Archived | " if r["archived"] else "")+
                    (f'Review of #{r["source_session_id"]} | ' if r.get("source_session_id") else "")+
                    f'{r["answered"]} answered | {r["created"]}', opens=True) for r in rows]
        if not items:
            choose(screen,"No completed examinations",[Item("back","Back")],searchable=False)
            return
        selected=choose_at(screen,"Inspect completed examinations",items,initial)
        if selected is None:
            return
        initial=selected
        show(screen,path,int(selected))


def manage(screen, path):
    """Manage retained examinations, including archived records."""
    initial = None
    while True:
        rows = list_sessions(path, include_archived=True)
        if not rows:
            choose(screen, "No retained examinations", [Item("back", "Back")], searchable=False)
            return
        items = [Item(str(r["id"]), r["name"] or "(unnamed)",
                      f'#{r["id"]} | ' +
                      ("Archived | " if r["archived"] else "") +
                      ("Completed" if r["completed"] else "Unfinished") +
                      f' | {r["created"]}', opens=True) for r in rows]
        key = choose_at(screen, "Manage examinations", items, initial)
        if key is None:
            return
        initial = key
        manage_exam_actions(screen, path, int(key))


def manage_exam_actions(screen, path, sid):
    initial = None
    while True:
        row = next((r for r in list_sessions(path, include_archived=True) if r["id"] == sid), None)
        if row is None:
            return
        label = f'#{sid} {row["name"] or "(unnamed)"}'
        action = choose_at(screen, label, [
            Item("rename", "Rename"),
            Item("restore", "Restore") if row["archived"] else Item("archive", "Archive"),
            Item("delete", "Delete permanently"), Item("back", "Back")], initial, navigation=True)
        if action in (None, "back"):
            return
        initial = action
        try:
            if action == "rename":
                name = prompt(screen, "Name (empty clears)", row["name"] or "")
                if name is not None:
                    rename_session(path, sid, name.strip() or None)
            elif action in ("archive", "restore"):
                archive_session(path, sid, action == "archive")
                initial = "restore" if action == "archive" else "archive"
            elif action == "delete":
                confirmation = prompt(screen, f"Delete {label} permanently? Type DELETE {sid}")
                if confirmation == f"DELETE {sid}":
                    discard_session(path, sid)
                    return
        except (ValueError, OSError, sqlite3.Error) as exc:
            choose(screen, "Error: " + str(exc), [Item("back", "Back")], searchable=False)


def subset_exam(screen, path, source=None, *, saved_result=None):
    filename = source
    questions = config = fields = None
    field_source = None

    def pick_file(earlier, previous):
        return (prompt(screen, "Subset JSON file", previous) if previous else
                prompt(screen, "Subset JSON file")) or None

    def pick_mode(earlier, previous):
        nonlocal filename, questions
        filename = source if source is not None else earlier[0]
        if not filename:
            return None
        questions = load_subset(path, Path(filename).expanduser())
        return choose_at(screen, f"Fixed subset: {len(questions)} questions",
                         [Item("adaptive", "Adaptive examination", opens=True),
                          Item("conventional", "Conventional examination", opens=True)], previous, searchable=False)

    def configure(earlier, previous):
        nonlocal config, fields, field_source
        config = load_config()
        if fields is None or field_source != filename:
            fields = [Field("name", "Name (optional)", Path(filename).stem),
                      Field("minutes", "Study minutes (blank = unlimited)", ""),
                      Field("instant", "Instant answers", True),
                      Field("active_right", "Active question on right", False),
                      Field("show_active_mastery", "Show active mastery", config.show_active_mastery)]
            field_source = filename
        return edit_form(screen, "Fixed subset examination", fields, validate_study)

    if source == "":
        return None
    steps = (pick_mode, configure) if source is not None else (pick_file, pick_mode, configure)
    result = collect_steps(*steps)
    if result is None:
        return None
    mode, (action, values) = result[-2:]
    options = {k: values[k] for k in ("instant", "active_right", "show_active_mastery")}
    kwargs = dict(name=values["name"].strip() or None, presentation_options=options)
    if mode == "adaptive":
        kwargs.update(adaptive=True, mastery_policy=config.policy, wider=[])
    sid = create_session(path, questions, **kwargs)
    return saved_result if action == "save" else (sid, dict(new_examination=True, **options,
        **study_options(values.get("minutes", ""))))

def export_subset(screen, path, managed=False):
    rows = list_sessions(path, include_archived=True)
    if not rows:
        choose(screen, "No retained examinations", [Item("back", "Back")], searchable=False)
        return
    items = [Item(str(r["id"]), r["name"] or "(unnamed)",
                  f'#{r["id"]} | {r["population"]} questions') for r in rows]
    initial = None
    while True:
        sid = choose_at(screen, "Save original examination population", items, initial)
        if sid is None:
            return
        initial = sid
        output = prompt(screen, "New subset name" if managed else "New subset JSON file",
                        f"subset-{sid}" if managed else f"subset-{sid}.json")
        if output:
            break
    if managed:
        target = member_path(path, output)
        library_dir(path).mkdir(parents=True, exist_ok=True)
    else:
        target = Path(output).expanduser()
    save_subset(path, int(sid), target)
    choose(screen, "Subset saved: " + output, [Item("back", "Back")], searchable=False)


def subset_library(screen, path):
    """Legacy direct library entry, sharing the same leaf actions."""
    initial = None
    while True:
        action = choose(screen, "Subset library", [
            Item("start-managed", "Start managed subset", opens=True),
            Item("save-managed", "Save examination as subset", opens=True),
            Item("rename-managed", "Rename subset", opens=True),
            Item("delete-managed", "Delete subset", opens=True)],
            initial_key=initial, searchable=False)
        if action is None:
            return None
        initial = action
        result = managed_subset_action(screen, path, action)
        if result is not None:
            return result
