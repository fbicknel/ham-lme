from ham_lme.tui import mastery_segments


def test_segments_states():
    assert mastery_segments("unseen",0,4) == "Progress: [----] 0/4"
    assert mastery_segments("reinforcing",2,4) == "Progress: [##--] 2/4"
    assert mastery_segments("mastered",4,4) == "Progress: [####] 4/4"
    assert mastery_segments("deferred",0,4) == "Progress: [----] 0/4"


def test_variable_levels():
    assert mastery_segments("reinforcing",3,6) == "Progress: [###---] 3/6"
    assert mastery_segments("mastered",3,3) == "Progress: [###] 3/3"


def test_narrow_progress():
    line = mastery_segments("reinforcing",8,16,24)
    assert len(line) <= 24
    assert line.endswith("8/16")
    assert mastery_segments("mastered",16,16,12) == "Progress: 16/16"
