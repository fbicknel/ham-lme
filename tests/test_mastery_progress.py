from ham_lme.engine import select_questions
from ham_lme.session import create_session, mastery_report, next_question, submit

def test_remaining_after_flub(sample_db):
    questions = select_questions(sample_db,5,"T",synthetic=True,seed=1)
    sid = create_session(sample_db,questions,adaptive=True)
    report = mastery_report(sample_db,sid)
    assert report["minimum_remaining"] == 5
    assert report["classes"]["T"] == {"population":5,"mastered":0}
    pos,q = next_question(sample_db,sid)
    wrong = next(letter for letter,choice in zip("ABCD",q.choices) if choice[0] != q.correct_choice)
    submit(sample_db,sid,pos,wrong+"C",1)
    assert mastery_report(sample_db,sid)["minimum_remaining"] == 19
