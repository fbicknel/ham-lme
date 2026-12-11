"""Terminal output trust boundary regressions; stored source data is unchanged."""
from contextlib import closing
import json
import unicodedata

import pytest

from ham_lme import cli, menu_layout as layout, terminal_text as display, tui
from ham_lme.database import connect
from ham_lme.selector import Item, Selection

BAD="before\x1b[2J\x9b31m\x07\x08\x7f\u202e\u2066\ud800\u2028after"


def assert_safe(value):
    assert all(unicodedata.category(c) not in ("Cc","Cf","Cs","Zl","Zp") for c in value)


@pytest.mark.parametrize("value",["\x00","\x1b[2J","\x9b31m","\u202e","\u2066","\ud800","\u2028","\u2029","\r","\t","\n"])
def test_single_line_controls_neutralized(value):
    assert_safe(display.safe_text("A"+value+"B"))
    assert display.safe_text("Café 日本語")== "Café 日本語"


def test_multiline_preserved_and_controls_neutralized():
    assert display.safe_text("A\r\nB\nC\tD\x1b",multiline=True)=="A\nB\nC D "
    assert display.wrap("a\nb",12)==["a","b"]


@pytest.mark.parametrize("width",[1,2,3,7,20])
def test_wide_and_combining_text_bounded(width):
    value="日本語é e\u0301🙂"*20
    clipped=display.clip(value,width)
    assert display.columns(clipped)<=width
    assert display.columns(display.pad(value,width))==width
    assert all(display.columns(line)<=width for line in display.wrap(value,width))


@pytest.mark.parametrize("kind",["navigation","data","input","message"])
@pytest.mark.parametrize("width",[12,32,80])
def test_frames_neutralize_controls_and_clip_cells(kind,width):
    state=Selection([Item("original"+BAD,"日本語"+BAD,BAD)])
    if kind=="navigation":
        frame=layout.navigation_frame(state,BAD,24,width)
    elif kind=="data":
        frame=layout.data_frame(state,BAD,24,width)
    elif kind=="input":
        frame,_=layout.input_frame(BAD,[("Input: ",BAD)],0,0,24,width,guidance=[BAD],error=BAD)
    else:
        frame,_=layout.message_frame(BAD,[BAD+"日本語"*50],0,24,width,guidance=BAD,pinned=((BAD,"normal"),))
    assert frame.lines
    for line in frame.lines:
        assert_safe(line.text)
        assert line.x+display.columns(line.text)<=width-1
    assert state.result()=="original"+BAD


def test_learning_wrap_and_last_mile_dynamic_text():
    lines=tui.wrap_lines([BAD+"日本語"*30],12)
    assert lines and all(display.columns(l)<=12 for l in lines)
    assert all(not any(unicodedata.category(c) in ("Cc","Cf","Cs","Zl","Zp") for c in l) for l in lines)
    class Screen:
        def addnstr(self,y,x,text,n,*attrs):
            assert_safe(text)
            assert display.columns(text)<=8 and n==len(text)
    display.write(Screen(),0,0,BAD+"日本語",8)


def test_cli_historical_label_sanitized_but_database_unchanged(sample_db,capsys):
    label="Historical\x1b[2J\nspoof\u202e"
    with closing(connect(sample_db)) as db,db:
        db.execute("UPDATE program SET label=? WHERE code='amateur-radio'",(label,))
    cli.main(["--db",str(sample_db),"program","list"])
    output=capsys.readouterr().out
    assert "Historical [2J spoof " in output
    assert_safe(output.rstrip("\n"))
    with closing(connect(sample_db)) as db:
        assert db.execute("SELECT label FROM program WHERE code='amateur-radio'").fetchone()[0]==label


def test_argparse_diagnostic_neutralizes_user_argument(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--unknown\x1b[2J\nspoof\u202e"])
    output=capsys.readouterr().err
    assert "\x1b" not in output and "\u202e" not in output and "\nspoof" not in output


def test_json_output_preserves_control_values_as_escaped_data(sample_db,capsys):
    label="Historical\x1b[2J\nspoof\u202e"
    with closing(connect(sample_db)) as db,db:
        db.execute("UPDATE program SET label=? WHERE code='amateur-radio'",(label,))
    cli.main(["--db",str(sample_db),"admin","program","list"])
    raw=capsys.readouterr().out
    assert "\x1b" not in raw and "\u202e" not in raw
    assert any(p["label"]==label for p in json.loads(raw))
