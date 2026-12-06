import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import publish_release as publish


@pytest.mark.parametrize("is_draft, prerelease, tag", [
    (False, False, "v1.1.1"), (True, True, "v1.1.1"), (True, False, "v9.0.0")
])
def test_refuse_wrong_release(monkeypatch, is_draft, prerelease, tag):
    monkeypatch.setattr(publish, "run", lambda *a, **k: json.dumps(
        dict(isDraft=is_draft, isPrerelease=prerelease, tagName=tag, assets=[])))
    with pytest.raises(ValueError):
        publish.draft("v1.1.1")


def test_draft_assets(monkeypatch):
    monkeypatch.setattr(publish, "run", lambda *a, **k: json.dumps(
        dict(isDraft=True, isPrerelease=False, tagName="v1.1.1",
             assets=[{"name": "SHA256SUMS"}])))
    assert publish.draft("v1.1.1") == {"SHA256SUMS"}


def test_notes_idempotent():
    original = "## What's Changed\n* PR #93\n"
    first = publish.merge_notes(original, "Release notes")
    assert publish.merge_notes(first, "Release notes") == first
    assert publish.merge_notes(first, "Updated").endswith(original)
    assert "Release notes" not in publish.merge_notes(first, "Updated")


def test_ci_checksums(tmp_path):
    package = tmp_path / "package.whl"
    package.write_bytes(b"wheel")
    sums = tmp_path / "SHA256SUMS"
    sums.write_text(publish.digest(package) + "  package.whl\n")
    publish.verify_ci(tmp_path, {"package.whl"})
    package.write_bytes(b"tampered")
    with pytest.raises(ValueError):
        publish.verify_ci(tmp_path, {"package.whl"})


def test_signature_identity_and_status(monkeypatch):
    key = "A" * 40
    monkeypatch.setattr(publish, "fingerprint", lambda: key)
    status = f"[GNUPG:] VALIDSIG {'B'*40} 2026-12-04 1 0 4 0 22 8 00 {key}"
    publish.require_signature(status, sha256=True)
    for bad in (status.replace(key, "C"*40), status + "\n[GNUPG:] EXPKEYSIG bad", status.replace("22 8", "22 10")):
        with pytest.raises(ValueError):
            publish.require_signature(bad, sha256=True)


def test_missing_release_tag(tmp_path, monkeypatch):
    import subprocess

    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    monkeypatch.setattr(publish, "ROOT", tmp_path)
    monkeypatch.setattr(publish, "preflight", lambda: None)
    monkeypatch.setattr(publish, "manifest", lambda: ("1.2.0", []))

    def local_run(*args, **kwargs):
        assert args == ("git", "rev-parse", "HEAD")
        return "a" * 40

    monkeypatch.setattr(publish, "run", local_run)
    with pytest.raises(SystemExit) as exc:
        publish.prepare()
    message = str(exc.value)
    assert "local release tag v1.2.0 is missing" in message
    assert "git tag -s v1.2.0" in message
    assert "git tag -v v1.2.0" in message
    assert "git push origin v1.2.0" in message
    assert "make publish" in message
