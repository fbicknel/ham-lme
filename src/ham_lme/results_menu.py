"""Shared framed completed-exam dashboard and read-only question inspection."""
from . import examination_results as evidence
from .selector import Item, choose, show_report, ResultLines
from .terminal_text import safe_text
from .desktop_viewer import DesktopViewer
from .figure_viewer import FigureManager
from .instruction import articles_for_question, article_revision


def show(screen,path,sid,*,report=show_report,pick=choose,reviewer=None):
    result=evidence.read(path,sid)
    summary = ResultLines(evidence.summary_lines(result))
    while report(screen,result.category+" | Results",summary,enter="Inspect questions", opens=True):
        if reviewer is not None:
            reviewer(screen,path,sid)
        else:
            inspect(screen,path,sid,report=report,pick=pick)


def inspect(screen,path,sid,*,report=show_report,pick=choose):
    result=evidence.read(path,sid)
    filters=[
        Item("missed","Incorrect, mixed and unanswered", opens=True),Item("incorrect","Incorrect or mixed", opens=True),
        Item("all","All questions", opens=True)]
    if result.adaptive:
        filters.append(Item("mastered","Recorded mastered questions", opens=True))
    scope = None
    while True:
        scope = pick(screen, result.category+" | Inspect answers", filters,
                     searchable=False, initial_key=scope)
        if scope is None:
            return
        _questions(screen, path, result, scope, report, pick)


def _questions(screen, path, result, scope, report, pick):
    items=[Item(str(i),f"Question {i+1} | "+safe_text(q.presentations[0].question.official_id),
                f"{q.outcome.title()} | {len(q.presentations)} record(s) | "+("Initial" if q.initial else "Supplementary"), opens=True)
           for i,q in enumerate(result.questions)
           if scope=="all" or (scope=="mastered" and q.mastery=="mastered")
           or (scope in ("missed","incorrect") and q.outcome in ("mixed","incorrect"))
           or (scope=="missed" and q.outcome=="unanswered")]
    if not items:
        report(screen,result.category+" | Inspect",["No questions in this category."])
        return
    initial=None
    while True:
        selected=pick(screen,result.category+" | Select question",items,initial_key=initial)
        if selected is None:
            return
        initial=selected
        item=result.questions[int(selected)]
        records=item.presentations
        if len(records) == 1:
            detail(screen, path, result.category, records[0], adaptive=result.adaptive,
                   report=report, pick=pick)
            continue
        options = [
            Item(str(i), f"Presentation {a.position+1}" if a.position is not None else "Not presented",
                 "Unanswered" if a.correct is None else "Correct" if a.correct else "Incorrect", opens=True)
            for i, a in enumerate(records)]
        presentation = None
        while True:
            presentation = pick(screen, "Select presentation", options, initial_key=presentation)
            if presentation is None:
                break
            detail(screen, path, result.category, records[int(presentation)],
                   adaptive=result.adaptive, report=report, pick=pick)


def detail(screen,path,category,p,*,adaptive=False,report=show_report,pick=choose):
    q=p.question
    # Preserve original displayed labels: Learning legacy letters, typed
    # Learning and all Practice use numeric positions.
    from .question_presentation import SessionChoice
    labels=tuple(str(i) for i in range(1,len(q.choices)+1)) if category=="Practice" or isinstance(q,SessionChoice) else tuple("ABCD"[:len(q.choices)])
    def label(positions):
        return ", ".join(labels[i-1] for i in positions)
    lines = ResultLines([f"{q.official_id} | Revision {q.revision}",
                         "Not presented" if p.position is None else f"Presentation {p.position+1}"])
    outcome = "Unanswered" if p.correct is None else "Correct" if p.correct else "Incorrect"
    role = "normal" if p.correct is None else "correct" if p.correct else "incorrect"
    lines.add(outcome, role)
    lines.extend(["", q.wording, ""])
    lines.add("Your selection: " + (label(p.selected) or "Unanswered"), role)
    lines.add("Correct selection: " + label(p.correct_positions), "correct")
    if category=="Learning":
        lines.append("Confidence: "+(p.confidence or "Unavailable"))
        if adaptive:
            lines.append("Retained mastery event: "+(p.mastery or "Unavailable"))
        lines.append("Instruction before answer: "+("Yes" if p.assisted else "No"))
    lines.append("")
    for i,(_,wording) in enumerate(q.choices,1):
        markers=[]
        if i in p.selected:
            markers.append("selected")
        if i in p.correct_positions:
            markers.append("correct")
        role = "correct" if i in p.correct_positions else "incorrect" if i in p.selected else "normal"
        lines.add(f"{labels[i-1]}. {wording}"+(" ["+", ".join(markers)+"]" if markers else ""), role)
    articles=articles_for_question(path,q.id)
    if q.figure:
        lines.extend(["","Figure: "+q.figure])
    if articles:
        lines.extend(["","Associated current instructional revisions available (read-only)."])
    if report(screen,category+" | Answer review",lines) is False:
        return
    if not q.figure and not articles:
        return
    actions=[Item("back","Back")]
    if q.figure:
        actions.append(Item("figure","View question figure"))
    actions.extend(Item("article:"+str(i),safe_text(a["title"]),f"Revision {a['revision']}") for i,a in enumerate(articles))
    while True:
        action=pick(screen,category+" | Associated material",actions,initial_key="back")
        if action in (None,"back"):
            return
        if action=="figure":
            try:
                with DesktopViewer() as backend, FigureManager(backend) as figures:
                    backend.check_available()
                    figures.show(path,q)
                    report(screen,"Figure",["Figure displayed. Enter closes viewer."])
            except (ValueError,OSError):
                report(screen,"Figure",["Figure unavailable; consult the administrator."])
        elif action.startswith("article:"):
            a=articles[int(action.split(":")[1])]
            lesson=article_revision(path,a["article_id"],a["revision"])
            report(screen,"Instruction (read-only)",[lesson["title"],f"Revision {lesson['revision']}","",
                lesson["body"],"","Provenance: "+lesson["provenance"],"License: "+lesson["license"]])
