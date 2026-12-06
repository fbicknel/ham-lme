import pytest
from ham_lme.database import connect, migrate
from ham_lme.instruction import save_revision
from ham_lme.instruction_reconcile import reconcile


@pytest.mark.parametrize("outcome", ["carried", "changed", "ambiguous", "withdrawn", "missing"])
def test_reconciliation(tmp_path, outcome):
    path = tmp_path / "test.db"
    migrate(path)
    def pool(db, revision):
        return db.execute("INSERT INTO pool(license_class,revision,effective_from,effective_to,source,synthetic) VALUES ('T',?,'2026-07-01','2030-06-30','test',0)", (revision,)).lastrowid
    def question(db, pid, official, wording):
        qid = db.execute("INSERT INTO question(pool_id,official_id,wording,correct_choice) VALUES (?,?,?,'A')", (pid,official,wording)).lastrowid
        db.executemany("INSERT INTO choice VALUES (?,?,?)", [(qid,c,c) for c in "ABCD"])
        return qid
    with connect(path) as db:
        old = question(db,pool(db,"old"),"T1A01","Original")
    save_revision(path,"Lesson","Body",[old],provenance="test",license="test")
    with connect(path) as db:
        pid = pool(db,"new")
        if outcome == "carried":
            question(db,pid,"T1A02","Original")
        elif outcome == "changed":
            question(db,pid,"T1A01","Changed")
        elif outcome == "ambiguous":
            question(db,pid,"T1A02","Original")
            question(db,pid,"T1A03","Original")
        elif outcome == "withdrawn":
            db.execute("INSERT INTO withdrawn_question VALUES (?,?,?)",(pid,"T1A01","test"))
        else:
            question(db,pid,"T1A02","Unrelated")
        reconcile(db,pid)
        assert db.execute("SELECT status FROM instructional_reconciliation").fetchone()[0] == outcome
        ids = [r[0] for r in db.execute("SELECT question_id FROM instructional_question")]
        assert old in ids
        assert len(ids) == (2 if outcome == "carried" else 1)
