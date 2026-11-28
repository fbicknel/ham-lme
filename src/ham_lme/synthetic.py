"""Deterministic, fictional question fixtures. Never an official pool."""
from .database import connect, migrate
from contextlib import closing

def seed(path):
    migrate(path)
    with closing(connect(path)) as db, db:
        if db.execute("SELECT 1 FROM pool LIMIT 1").fetchone():
            raise ValueError("Synthetic seed requires an empty database")
        for cls in ("T", "G", "E"):
            pool = db.execute(
                "INSERT INTO pool(license_class,revision,effective_from,effective_to,source,synthetic) VALUES (?,?,?,?,?,1)",
                (cls, "fixture-2", "2020-01-01", "2099-12-31", "Synthetic fixture")
            ).lastrowid
            for n in range(1, 12):
                add_question(db, pool, cls, n, withdrawn=n == 11)
            old = db.execute(
                "INSERT INTO pool(license_class,revision,effective_from,effective_to,source,synthetic) VALUES (?,?,?,?,?,1)",
                (cls, "fixture-1", "2019-01-01", "2019-12-31", "Synthetic fixture")
            ).lastrowid
            add_question(db, old, cls, 1, revised=True)

def add_question(db, pool, cls, n, withdrawn=False, revised=False):
    a = n + {"T": 0, "G": 10, "E": 20}[cls]
    key = "ABCD"[(n - 1) % 4]
    wording = f"Synthetic {cls} fixture: what is {a} + 2?"
    if revised:
        wording += " (historical wording)"
    if n in (7,8):
        wording += "\n\nAssume ordinary integer arithmetic. Consider the values given above and choose the statement that correctly describes the result of adding two to the starting value."
    if n == 9:
        wording = "Synthetic fixture: which option refers to option A?"
        key = "B"
    q = db.execute(
        "INSERT INTO question(pool_id,official_id,wording,correct_choice,withdrawn,shuffle_safe,figure) VALUES (?,?,?,?,?,?,?)",
        (pool, f"SYN-{cls}-{n:02}", wording, key, int(withdrawn), int(n != 9),
         "synthetic-figure.svg" if n == 10 else None)
    ).lastrowid
    for i, letter in enumerate("ABCD"):
        answer = str(a + 2 if letter == key else a + 3 + i)
        if n in (6,8):
            answer += " is the proposed result of the calculation. This fictional answer deliberately includes a longer explanation to exercise hanging indentation and scrolling in a narrow terminal pane."
        if n == 9:
            answer = ("A fictional item", "Option A", "Neither item", "Another item")[i]
        db.execute("INSERT INTO choice VALUES (?,?,?)", (q, letter, answer))
    for topic, primary in (("fixture.arithmetic", 1), ("fixture.overlap", 0)):
        db.execute("INSERT OR IGNORE INTO topic(name) VALUES (?)", (topic,))
        tid = db.execute("SELECT id FROM topic WHERE name=?", (topic,)).fetchone()[0]
        db.execute("INSERT INTO question_topic VALUES (?,?,?)", (q, tid, primary))
