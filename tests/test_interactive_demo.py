from io import StringIO
from ham_lme.demo import demonstrate


def test_interactive_advance():
    stream = StringIO()
    commands = iter(["r","nan","7","q"])
    demonstrate(stream,interactive=True,read=lambda _: next(commands))
    output = stream.getvalue()
    assert "Virtual day 0: 0/5 due" in output
    assert "No questions due." in output
    assert "Enter positive days" in output
    assert "Virtual day 7: 5/5 due" in output


def test_interactive_review():
    stream = StringIO()
    commands = iter(["7","r","A","B","C","D","A","q"])
    demonstrate(stream,interactive=True,read=lambda _: next(commands))
    output = stream.getvalue()
    assert "interval 14 days" in output
    assert "Virtual day 7: 0/5 due" in output
