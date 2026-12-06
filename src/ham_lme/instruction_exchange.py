"""Versioned JSON exchange for one instructional article, without learner data."""
import hashlib
import json
from contextlib import closing
from .database import connect
from .instruction import save_revision

MAX_BYTES = 4 * 1024 * 1024


def fingerprint(db, qid):
    row = db.execute("SELECT * FROM question WHERE id=?", (qid,)).fetchone()
    if row is None:
        raise ValueError("Unknown question")
    choices = [list(c) for c in db.execute(
        "SELECT letter,wording FROM choice WHERE question_id=? ORDER BY letter", (qid,))]
    figure = None
    if row["figure"]:
        digests = []
        for ref in row["figure"].split(","):
            image = db.execute(
                "SELECT image FROM pool_figure WHERE pool_id=? AND figure_id=?",
                (row["pool_id"], ref)).fetchone()
            if image is None:
                raise ValueError("Missing question figure")
            digests.append(hashlib.sha256(image[0]).hexdigest())
        figure = digests[0] if len(digests) == 1 else digests
    content = [row["wording"], choices, row["correct_choice"], figure]
    return hashlib.sha256(json.dumps(content, ensure_ascii=False,
                                    separators=(",", ":")).encode("utf-8")).hexdigest()


def export_questions(path, output, classes=("T", "G", "E")):
    from .engine import select_questions
    questions = select_questions(path, None, classes)
    with closing(connect(path)) as db:
        db.execute("BEGIN")
        records = []
        for q in questions:
            records.append(dict(license_class=q.license_class, revision=q.revision,
                official_id=q.official_id, fingerprint=fingerprint(db,q.id),
                wording=q.wording, choices=dict(q.choices), correct_choice=q.correct_choice,
                figure=q.figure))
    with open(output, "x", encoding="utf-8") as stream:
        json.dump(dict(version=1, questions=records), stream, indent=2, ensure_ascii=False)
        stream.write("\n")


def import_article(path, source):
    with open(source, "rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Instructional package exceeds size limit")
    data = json.loads(raw.decode("utf-8"))
    fields = {"version","title","body","provenance","license","references","questions"}
    if not isinstance(data, dict) or set(data) != fields or type(data["version"]) is not int or data["version"] != 1:
        raise ValueError("Invalid instructional package version or fields")
    if not isinstance(data["references"], list) or not isinstance(data["questions"], list) or not data["questions"]:
        raise ValueError("Expected references and nonempty question list")
    ids = []
    with closing(connect(path)) as db:
        db.execute("BEGIN")
        for member in data["questions"]:
            keys = ("license_class","revision","official_id","fingerprint")
            if not isinstance(member, dict) or set(member) != set(keys) or any(
                    not isinstance(member[k], str) or not member[k] for k in keys):
                raise ValueError("Invalid question reference")
            rows = db.execute(
                """SELECT q.id FROM question q JOIN pool p ON p.id=q.pool_id
                   WHERE p.license_class=? AND p.revision=? AND q.official_id=?
                   AND q.withdrawn=0""", tuple(member[k] for k in keys[:3])).fetchall()
            if len(rows) != 1 or fingerprint(db, rows[0][0]) != member["fingerprint"]:
                raise ValueError("Unavailable, ambiguous or changed question: " + member["official_id"])
            ids.append(rows[0][0])
    return save_revision(path, data["title"], data["body"], ids,
                         provenance=data["provenance"], license=data["license"],
                         references=data["references"])
