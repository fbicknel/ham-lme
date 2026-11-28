from ham_lme.tui import instant_complete, CREG, wrap_lines

def test_instant_complete():
    for answer in "ABCD":
        for confidence in "CREG":
            assert instant_complete(answer+confidence)
            assert instant_complete(answer.lower()+"-"+confidence.lower())
    for invalid in ("", "C", "C-", "CX", "XG", "CCG", "C--C", " C", "CC "):
        assert not instant_complete(invalid)

def test_legend():
    assert " ".join(wrap_lines([CREG],27)) == CREG
