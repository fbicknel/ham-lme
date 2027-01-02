"""Readable administrative reports, with full detail available without truncation."""
from .selector import Item, choose, show_report
from .pool_cli import report_lines


def _field(label,value):
    return f"{label}: {value if value is not None else 'Not available'}"


def _publication(p):
    if p is None:
        return ["No effective publication."]
    return [_field("Publication ID",p["id"]),_field("Revision",p["revision"]),
            _field("Effective from",p["effective_from"]),_field("Effective to",p["effective_to"]),
            _field("Installed at (UTC)",p["installed_at"])]


def _provenance(p):
    return [_field("Revision",p["revision"]), "", "Source location:", p["source"],
            "", "SHA-256 source checksum:", p["source_checksum"] or "Not available"]


def source_pages(source):
    """Summary first; history and long provenance fields remain accessible."""
    ns=source["namespace"]
    current=source["current_publication"]
    history=source["publication_history"]
    assignments=source["qualification_assignments"]
    overview=["SOURCE IDENTITY",_field("Namespace",ns),_field("Source ID",source["id"]),
              _field("Kind",source["kind"].title()),
              _field("Divisibility","Divisible" if source["divisible"] else "Indivisible"),
              _field("Radio class",source["radio_class"]) if source["radio_class"] else "Generalized source",
              "", "CURRENT PUBLICATION",_field("As of",source["as_of"]),*_publication(current),
              "",_field("Retained publications",len(history)),
              _field("Explicit qualification assignments",len(assignments))]
    if source["radio_class"]:
        overview.append("Built-in radio membership is separate from explicit assignments.")
    pages=[("overview","Overview",overview)]
    if history:
        lines=[]
        for p in history:
            lines.extend([f"PUBLICATION #{p['id']}"+(" (current)" if current and p["id"]==current["id"] else ""),
                          *_publication(p)[1:],""])
        pages.append(("history",f"Publication history ({len(history)})",lines))
        for p in history:
            pages.append((f"provenance:{p['id']}",f"Provenance | {p['revision']}",_provenance(p)))
    lines=[]
    for a in assignments:
        lines.extend([f"{a['program_code']} / {a['qualification_code']}",
                      _field("Assignment ID",a["id"]),_field("Mode",a["mode"]),
                      _field("Authority",a["authority"]),"Selected identities:",
                      *(["Entire source"] if a["selected_identities"] is None else
                        a["selected_identities"] or ["(none)"]),""])
    pages.append(("assignments",f"Qualification assignments ({len(assignments)})",
                  lines or ["No explicit qualification assignments."]))
    return pages


def _count(value):
    return len(value) if isinstance(value,list) else value


def candidate_pages(report):
    """Every saved report field remains accessible; summary is deliberately concise."""
    if "entries" in report:
        overview=["NCVEC DOCX | STAGED, NOT INSTALLED",
                  _field("Publications",len(report["entries"]))]
        pages=[]
        for n,e in enumerate(report["entries"]):
            code=e["license_class"]
            overview.extend(["",f"CLASS {code}",_field("Revision",e["metadata"]["revision"]),
                             _field("Active questions",e["active"]),_field("Withdrawn",e["withdrawn"]),
                             *[_field(k.replace("_"," ").title(),_count(v)) for k,v in e["changes"].items()]])
            pages.append((f"entry:{n}",f"Class {code} — changes and provenance",report_lines(e)))
        pages.append(("baseline","Installed baseline",[_field("SHA-256 baseline",report["baseline"])]))
    else:
        overview=["CSV CHOICE IMPORT | STAGED, NOT INSTALLED",
                  _field("Namespace",report["namespace"]),_field("Revision",report["revision"]),
                  _field("Kind",report["kind"].title()),
                  _field("Divisibility","Divisible" if report["divisible"] else "Indivisible"),
                  _field("Effective from",report["effective_from"]),_field("Effective to",report["effective_to"]),
                  "", "POPULATION",*report_lines(report["population"]), "", "CHANGES"]
        keys=("added","missing","changed","status_changed","reference_changed","unchanged",
              "pending_subset_reviews","instruction_reviews")
        overview.extend(_field(k.replace("_"," ").title(),len(report[k])) for k in keys)
        pages=[("provenance","Provenance",["Source location:",report["source"],"",
                 "SHA-256 source checksum:",report["checksum"]]),
               *[(k,k.replace("_"," ").title()+f" ({len(report[k])})",
                  report_lines({k:report[k]})) for k in keys],
               ("assignments","Proposed qualification assignments",report_lines({"assignments":report["assignments"]}))]
    # Exact saved report is a fallback for any fields added in future versions.
    pages.append(("full","Complete saved report",report_lines(report)))
    return [("overview","Overview",overview),*pages]


def view(screen,title,pages,*,continue_label=None):
    """Show the overview on entry; Enter opens a detail selector, Esc exits.

    A mutation workflow must explicitly select Continue, then confirm separately.
    Returning from any detail page preserves the last selected section.
    """
    if not show_report(screen,title,pages[0][2],enter="Details", opens=True):
        return False
    initial="overview"
    while True:
        items=[Item(key,label,opens=True) for key,label,_ in pages]
        if continue_label:
            items.append(Item("continue",continue_label))
        items.append(Item("back","Back"))
        selection=choose(screen,title,items,initial_key=initial,searchable=False)
        if selection in (None,"back"):
            return False
        if selection=="continue":
            return True
        initial=selection
        _,label,lines=next(p for p in pages if p[0]==selection)
        show_report(screen,label,lines)
