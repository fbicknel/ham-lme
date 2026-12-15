"""Smoke-test the manual launcher in a child with isolated caller settings."""
import os
from pathlib import Path
import subprocess
import sys

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "iiib_acceptance.py"


@pytest.mark.parametrize("flags", [[], ["--review"]])
@pytest.mark.parametrize("answers,visits", [("n\n", 1), ("y\nn\n", 2)])
def test_disposable_acceptance(tmp_path, answers, visits, flags):
    caller = tmp_path / "caller"
    caller.mkdir()
    env = dict(os.environ, TMPDIR=str(tmp_path))
    for key in ("DATA", "CONFIG", "CACHE", "STATE"):
        env[f"XDG_{key}_HOME"] = str(caller)
    probe = """
import runpy, sys
from pathlib import Path
from ham_lme import menu, session, practice_session, practice_definition
from ham_lme.paths import database_path
from ham_lme.session_scope import examination_scope

seen = []
def launch(path):
    assert path == database_path()
    assert path.is_relative_to(Path.cwd())
    if seen:
        assert path == seen[0]
        assert session.session_status(path, 1)["completed"]
    else:
        status = session.session_status(path, 1)
        if "--review" in sys.argv:
            assert status["completed"] and status["answered"] == 5
        else:
            assert not status["completed"] and status["answered"] == 4
            pos, question = session.next_question(path, 1)
            session.submit(path, 1, pos, "AC", 1.0)
        definition, = practice_definition.list_definitions(path, program_code="amateur-radio")
        sid = practice_session.start(path, definition["id"])
        profile = examination_scope(path, sid)["practice_profile"]
        assert profile["sources"][0]["count"] == 3
    seen.append(path)

menu.launch = launch
expected = int(sys.argv.pop())
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
assert len(seen) == expected
assert not seen[0].exists()
"""
    subprocess.run([sys.executable, "-c", probe, str(SCRIPT), *flags, str(visits)],
                   input=answers, text=True, cwd=tmp_path, env=env, check=True, timeout=30)
    assert list(caller.iterdir()) == []
