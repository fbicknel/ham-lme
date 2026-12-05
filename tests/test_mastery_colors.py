from ham_lme.tui import progress_category, feedback_lines


def test_progress_categories():
    assert progress_category("Progress: [----] 0/4") == "empty"
    assert progress_category("Progress: [##--] 2/4") == "partial"
    assert progress_category("Progress: 6/6") == "full"
    assert progress_category("Progress: invalid") is None


def test_text_only_feedback():
    info = dict(status="reinforcing",level=2,levels=4,prior=None,
                failed_cycles=0,max_cycles=2,interval=4,presentations=1,incorrect=0)
    plain = feedback_lines(info,answered=True,graphical=False)
    visual = feedback_lines(info,answered=True)
    assert visual[:-1] == plain
    assert visual[-1] == "Progress: [##--] 2/4"
