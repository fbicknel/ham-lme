import importlib.util
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("release_local", ROOT / "scripts/release_local.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


def test_manifest_matches_version():
    version, entries = release.manifest()
    assert f"dist/ham_lme-{version}.tar.gz" in entries


@pytest.mark.parametrize("change", ["duplicate", "missing", "wrong-version", "glob"])
def test_manifest_rejects_invalid_entries(tmp_path, change):
    shutil.copy(ROOT / "pyproject.toml", tmp_path)
    content = (ROOT / "MANIFEST").read_text()
    if change == "duplicate":
        content += "\nREADME.md\n"
    elif change == "missing":
        content = content.replace("README.md\n", "")
    elif change == "wrong-version":
        version, _ = release.manifest()
        content = content.replace(version, "0.0.0")
    else:
        content = content.replace("README.md", "*.md")
    (tmp_path / "MANIFEST").write_text(content)
    with pytest.raises(ValueError):
        release.manifest(tmp_path)


def test_fingerprint_requires_full_primary(monkeypatch):
    monkeypatch.setenv("SIGNING_KEY", "1234")
    with pytest.raises(ValueError):
        release.fingerprint()


def test_make_release_order():
    if not shutil.which("make"):
        pytest.skip("GNU make unavailable")
    result = subprocess.run(["make", "-n", "release"], cwd=ROOT,
                            check=True, capture_output=True, text=True)
    commands = result.stdout
    steps = ["release_local.py preflight", "rm -rf -- build dist",
             "-m pytest -q", "-m pip_audit", "-m bandit",
             "release_local.py manifest", "-m build",
             "release_local.py checksum", "release_local.py bundle"]
    offsets = [commands.index(step) for step in steps]
    assert offsets == sorted(offsets)
    assert "git push" not in commands
    assert "git tag" not in commands
