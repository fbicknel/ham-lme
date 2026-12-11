"""Portable fixed membership files; exact revision identities, not database row IDs."""
import json
import random
from contextlib import closing
from .database import connect
from .engine import Question
from .session import review_population


def save_subset(path, sid, output):
    with closing(connect(path)) as db:
        questions, _ = review_population(db, sid)
        from .session_scope import _stored
        scope = _stored(db,sid)
        if scope is not None and scope["program"]!="amateur-radio":
            raise ValueError("Radio subset version 1 requires an Amateur radio examination")
        for q in questions:
            owner = db.execute("""SELECT p.program_code,p.license_class FROM question q
                JOIN pool p ON p.id=q.pool_id WHERE q.id=?""",(q.id,)).fetchone()
            if owner is None or tuple(owner)!=("amateur-radio",q.license_class):
                raise ValueError("Radio subset version 1 cannot represent source-owned or reassigned questions")
    if not questions:
        raise ValueError("Source examination has no initial questions")
    from .question_presentation import SessionChoice
    if any(isinstance(q,SessionChoice) for q in questions):
        raise ValueError("Typed questions are not supported by radio subset version 1")
    data = dict(version=1, questions=[dict(license_class=q.license_class,
        revision=q.revision, official_id=q.official_id) for q in questions])
    with open(output, "x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2)
        stream.write("\n")


def load_subset(path, source, *, seed=None):
    with open(source, encoding="utf-8") as stream:
        data = json.load(stream)
    if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError("Expected subset version 1")
    members = data.get("questions")
    if not isinstance(members,list) or not members:
        raise ValueError("Subset requires questions")
    rng = random.Random(seed)
    result = []
    seen = set()
    with closing(connect(path)) as db:
        db.execute("BEGIN")
        for member in members:
            keys = ("license_class","revision","official_id")
            if not isinstance(member,dict) or set(member) != set(keys) or any(
                    not isinstance(member[k],str) or not member[k] for k in keys):
                raise ValueError("Invalid subset member")
            identity = tuple(member[k] for k in keys)
            if identity in seen:
                raise ValueError("Duplicate subset member")
            seen.add(identity)
            rows = db.execute("""SELECT q.*,p.license_class,p.revision FROM question q
                JOIN pool p ON p.id=q.pool_id WHERE p.license_class=? AND p.revision=?
                AND q.official_id=? AND q.withdrawn=0""",identity).fetchall()
            if len(rows) != 1:
                raise ValueError("Unavailable or ambiguous subset member: "+"/".join(identity))
            row = rows[0]
            choices = [tuple(c) for c in db.execute(
                "SELECT letter,wording FROM choice WHERE question_id=? ORDER BY letter",(row["id"],))]
            if len(choices) != 4:
                raise ValueError("Subset question lacks four choices")
            if row["shuffle_safe"]:
                rng.shuffle(choices)
            result.append(Question(row["id"],row["official_id"],row["license_class"],
                row["revision"],row["wording"],tuple(choices),row["correct_choice"],row["figure"]))
    return result
