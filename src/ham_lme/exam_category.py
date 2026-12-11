"""Internal examination category guards, including pre-category schema compatibility."""

def is_practice(db,sid):
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='practice_session'").fetchone() is None:
        return False
    return db.execute("SELECT 1 FROM practice_session WHERE session_id=?",(sid,)).fetchone() is not None


def require_learning(db,sid):
    if is_practice(db,sid):
        raise ValueError("Practice examination is not a Learning session")
