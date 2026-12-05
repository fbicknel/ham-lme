from datetime import datetime, timezone
from ham_lme.retention import Evidence
from ham_lme.scheduler import filler_weight, choose_filler


def event(sid, correct):
    return Evidence(sid,0,datetime.now(timezone.utc),correct,"C",1,"measured","mastered",4)


def test_filler_weight_bounds():
    assert 1 < filler_weight([event(i,True) for i in range(20)]) < 1.5
    assert filler_weight([]) == 1.5
    assert 1.5 < filler_weight([event(i,False) for i in range(20)]) < 2


def test_filler_excludes_current_session(monkeypatch):
    monkeypatch.setattr("ham_lme.scheduler.history",
                        lambda db,qid: [event(1,qid==1),event(2,qid!=1)])
    candidates = [{"question_id":1},{"question_id":2}]
    class RNG:
        def choices(self, items, weights, k):
            assert items == candidates
            assert weights[1] > weights[0]
            assert k == 1
            return [items[1]]
    assert choose_filler(None,2,candidates,RNG()) == candidates[1]


def test_empty_filler():
    assert choose_filler(None,1,[]) is None
