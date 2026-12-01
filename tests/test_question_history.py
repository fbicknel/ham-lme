from ham_lme.engine import select_questions
from ham_lme.session import create_session, next_question, submit, question_history, discard_session
from ham_lme.tui import history_line


def test_retained_history(sample_db):
    q = select_questions(sample_db, 1, "T", synthetic=True)[0]
    assert history_line(question_history(sample_db, q.id)) == "History: 0/0 correct (unanswered)"
    ids = []
    for correct in (True, False):
        sid = create_session(sample_db, [q])
        ids.append(sid)
        pos, question = next_question(sample_db, sid)
        letter = next(d for d, c in zip("ABCD", question.choices)
                      if (c[0] == question.correct_choice) == correct)
        submit(sample_db, sid, pos, letter + "G", 1)
    assert history_line(question_history(sample_db, q.id)) == "History: 1/2 correct (50%)"
    discard_session(sample_db, ids[-1])
    assert history_line(question_history(sample_db, q.id)) == "History: 1/1 correct (100%)"


def test_history_rounding():
    assert history_line({"presentations": 6, "incorrect": 1}) == "History: 5/6 correct (83%)"
