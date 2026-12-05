from io import StringIO
from ham_lme.demo import demonstrate


def test_adaptive_demo_recovery():
    stream = StringIO()
    commands = iter(["7","r","B","q"])
    demonstrate(stream,interactive=True,read=lambda _: next(commands))
    output = stream.getvalue()
    assert "Incorrect: reinforcing" in output
    assert "Next after" in output


def test_adaptive_demo_success():
    stream = StringIO()
    commands = iter(["7","r","A","B","C","D","A","q"])
    demonstrate(stream,interactive=True,read=lambda _: next(commands))
    output = stream.getvalue()
    assert "Review outcome: mastered" in output
    assert "Virtual day 7: 0/5 due" in output
