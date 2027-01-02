from ham_lme.engine import select_questions
from ham_lme.session import create_session, next_question, submit, question_history, discard_session
from ham_lme.tui import history_line
from ham_lme.learn_o_meter import QuestionProgress


def test_retained_history(sample_db):
    q = select_questions(sample_db, 1, "T", synthetic=True)[0]
    assert history_line(question_history(sample_db, q.id)) == "History: unanswered"
    ids = []
    for correct in (True, False):
        sid = create_session(sample_db, [q])
        ids.append(sid)
        pos, question = next_question(sample_db, sid)
        letter = next(d for d, c in zip("ABCD", question.choices)
                      if (c[0] == question.correct_choice) == correct)
        submit(sample_db, sid, pos, letter + "G", 1)
    assert question_history(sample_db, q.id) == {"presentations": 2, "incorrect": 1}
    discard_session(sample_db, ids[-1])
    assert question_history(sample_db, q.id) == {"presentations": 1, "incorrect": 0}


def test_history_rounding():
    assert history_line({"symbols": ".|||||"}, progress=QuestionProgress(6, True, True, 5, 1)).endswith("83%")
