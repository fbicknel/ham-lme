import json
from pathlib import Path
import sys
import subprocess

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import publish_release as publish


@pytest.mark.parametrize("is_draft, prerelease, tag", [
    (False, False, "v1.1.1"), (True, True, "v1.1.1"), (True, False, "v9.0.0")
])
def test_refuse_wrong_release(monkeypatch, is_draft, prerelease, tag):
    monkeypatch.setattr(publish.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(
        a, 0, json.dumps(dict(isDraft=is_draft, isPrerelease=prerelease, tagName=tag, assets=[])), ""))
    with pytest.raises(ValueError):
        publish.draft("v1.1.1")


def test_draft_assets(monkeypatch):
    monkeypatch.setattr(publish.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(
        a, 0, json.dumps(dict(isDraft=True, isPrerelease=False, tagName="v1.1.1",
             assets=[{"name": "SHA256SUMS"}])), ""))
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


@pytest.mark.parametrize("runs, expected", [
    ([dict(status="in_progress", conclusion="", url="https://example.com/run")], "not yet complete"),
    ([dict(status="completed", conclusion="failure", url="https://example.com/run")], "concluded: failure"),
    ([dict(status="completed", conclusion="success", url="https://example.com/run")], "release permissions"),
    ([], "No matching CI run"),
])
def test_missing_draft(monkeypatch, runs, expected):
    monkeypatch.setattr(publish.subprocess, "run", lambda *a, **k:
                        subprocess.CompletedProcess(a, 1, "", "release not found\n"))

    def workflow(*args, **kwargs):
        assert args[:3] == ("gh", "run", "list")
        assert args[args.index("--branch") + 1] == "v1.4.0"
        return json.dumps(runs)

    monkeypatch.setattr(publish, "run", workflow)
    with pytest.raises(SystemExit) as exc:
        publish.draft("v1.4.0")
    message = str(exc.value)
    assert "draft not found or not accessible" in message
    assert expected in message
    assert "retry make publish" in message
    assert "\n" in message


def test_missing_draft_workflow_lookup_fails(monkeypatch):
    monkeypatch.setattr(publish.subprocess, "run", lambda *a, **k:
                        subprocess.CompletedProcess(a, 1, "", "release not found"))

    def fail(*args, **kwargs):
        raise subprocess.CalledProcessError(1, args)

    monkeypatch.setattr(publish, "run", fail)
    with pytest.raises(SystemExit, match="Could not determine CI status"):
        publish.draft("v1.4.0")


@pytest.mark.parametrize("error", ["HTTP 403: Forbidden", "authentication required", "network unavailable"])
def test_other_release_lookup_failures(monkeypatch, error):
    monkeypatch.setattr(publish.subprocess, "run", lambda *a, **k:
                        subprocess.CompletedProcess(a, 1, "", error))

    def unexpected(*args, **kwargs):
        pytest.fail("Unexpected CI lookup for unrelated CLI error")

    monkeypatch.setattr(publish, "run", unexpected)
    with pytest.raises(SystemExit, match=error):
        publish.draft("v1.4.0")


@pytest.mark.parametrize("assets, missing", [
    (set(), "SHA256SUMS"),
    ({"SHA256SUMS"}, "package.whl"),
    ({"SHA256SUMS", "package.whl"}, None),
])
def test_prepare_checks_draft_before_local_verification(tmp_path, monkeypatch, assets, missing):
    monkeypatch.setattr(publish, "ROOT", tmp_path)
    monkeypatch.setattr(publish, "preflight", lambda: None)
    monkeypatch.setattr(publish, "manifest", lambda: ("1.4.0", ["dist/package.whl"]))
    monkeypatch.setattr(publish.subprocess, "run", lambda *a, **k:
                        subprocess.CompletedProcess(a, 0))
    monkeypatch.setattr(publish, "draft", lambda tag: assets)
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "release-1.4.0.md").write_text("Notes")

    def local_run(*args, **kwargs):
        if args[0:3] == ("gh", "run", "list"):
            return json.dumps([dict(status="in_progress", conclusion="", url="https://example.com/run")])
        if args[0:2] == ("git", "ls-remote"):
            return "a" * 40 + " refs/tags/v1.4.0"
        assert args[0:2] == ("git", "rev-parse")
        return "a" * 40

    monkeypatch.setattr(publish, "run", local_run)

    class ReachedVerify(Exception):
        pass

    def verify():
        raise ReachedVerify()

    monkeypatch.setattr(publish, "verify", verify)
    if missing:
        with pytest.raises(SystemExit, match="draft missing CI assets") as exc:
            publish.prepare()
        assert missing in str(exc.value)
    else:
        with pytest.raises(ReachedVerify):
            publish.prepare()
