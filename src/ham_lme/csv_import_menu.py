"""Contextual guidance and file selection for the CSV choice adapter."""
from .csv_adapter import REQUIRED, OPTIONAL
from .file_chooser import browse_csv, terminal_csv, validate_document
from .selector import Item, choose, show_report
from .form import edit_text

EXAMPLE = "\n".join((
    ",".join(REQUIRED),
    "q1,1,Is 2 + 2 equal to 4?,single-choice,yes,Yes,true",
    "q1,1,Is 2 + 2 equal to 4?,single-choice,no,No,false",
    "q2,1,Select even numbers,multiple-selection,a,2,true",
    "q2,1,Select even numbers,multiple-selection,b,3,false",
    "q2,1,Select even numbers,multiple-selection,c,4,true",
)) + "\n"


def format_help(screen):
    show_report(screen,"CSV choice-import format",[
        "UTF-8 comma-separated text (CSV); one row per answer choice.",
        "Include a header. Column order may vary; surrounding spaces and tabs in headings and control values are ignored.", "",
        "REQUIRED COLUMNS",
        "question_id — stable source question identity",
        "question_revision — revision of that question",
        "wording — question text, repeated on every choice row",
        "answer_kind — single-choice or multiple-selection",
        "choice_id — unique stable identity within the question",
        "choice_text — displayed answer text",
        "correct — lowercase true or false", "",
        "Repeat identical question metadata on each row. Single-choice needs exactly one correct answer; multiple-selection needs one or more. At least two choices per question.",
        "Quote fields containing commas, quotes or line breaks using normal CSV quoting.",
        "OPTIONAL COLUMNS",
        ", ".join(OPTIONAL),
        "source_reference: reference in original source; shuffle_safe: true/false (default false); status: active/deprecated/retired/archived (default active).",
        "", "EXAMPLE (each line is one CSV row):", *EXAMPLE.splitlines(),
        "", "Namespace, publication revision, divisibility and effective dates are supplied after selecting the document.",
        "Stable IDs cannot begin or end with whitespace; internal spaces remain literal. Question and choice text are preserved. For a clean file, run ham-lme admin source example > math.csv in your shell.",
        "Limits: 64 MiB, 20,000 questions, 200,000 records, 128 choices per question, 512 characters per ID and 32,768 per text field.",
        "Terminal control and unsafe formatting characters are rejected; ordinary quoted multiline text is supported.",
        "This is a local import adapter, not a public interchange standard.",
    ])


def select_csv_location(screen, *, remote=False):
    """Explain the import before asking for a file or URL; help is revisitable."""
    if not show_report(screen,"Import CSV question source",[
        "Import a UTF-8 CSV document containing single-choice or multiple-selection questions.",
        "The file must have a header and one row per choice, with stable question/revision and choice IDs.",
        "", "Format help includes the required columns and a complete example.",
        "The document will be staged for review, not installed.",
        "Next, provide source metadata, then confirm staging.",
    ],enter="Continue"):
        return None
    initial="url" if remote else "browse"
    while True:
        items = ([Item("url","Enter HTTPS CSV URL")] if remote else
                 [Item("browse","Browse for CSV file","Desktop file chooser, or terminal browser"),
                  Item("terminal","Browse in terminal","Search directories and CSV files", opens=True),
                  Item("path","Enter file path manually")])
        items += [Item("help","CSV format and example", opens=True),Item("back","Back")]
        action=choose(screen,"CSV import | Choose document",items,initial_key=initial,searchable=False)
        if action in (None,"back"):
            return None
        initial=action
        if action=="help":
            format_help(screen)
            continue
        if action=="browse":
            path=browse_csv(screen)
            if path is not None:
                return str(path)
        elif action=="terminal":
            path=terminal_csv(screen)
            if path is not None:
                return str(path)
        elif action=="path":
            value=edit_text(screen,"Local CSV path")
            if value is not None:
                try:
                    return str(validate_document(value))
                except (ValueError,OSError) as exc:
                    show_report(screen,"Invalid document",[str(exc)])
        elif action=="url":
            value=edit_text(screen,"HTTPS CSV URL")
            if value is not None:
                if value.strip():
                    return value.strip()
                show_report(screen,"Invalid URL",["Enter the HTTPS address of a CSV document."])
