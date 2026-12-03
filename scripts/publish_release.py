"""Prepare an existing GitHub draft; never publish or overwrite assets."""
import hashlib
import json
from pathlib import Path
import tempfile

from release_local import ROOT, manifest, fingerprint, preflight, verify, run

REPO = "fbicknel/ham-lme"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def draft(tag):
    data = json.loads(run("gh", "release", "view", tag, "--repo", REPO,
                          "--json", "isDraft,isPrerelease,tagName,assets", capture=True))
    if not data["isDraft"] or data["isPrerelease"] or data["tagName"] != tag:
        raise ValueError("Expected an existing stable draft; published releases are untouched")
    return {asset["name"] for asset in data["assets"]}


def prepare():
    preflight()
    version, entries = manifest()
    tag = "v" + version
    head = run("git", "rev-parse", "HEAD", capture=True).strip()
    if run("git", "rev-parse", tag + "^{commit}", capture=True).strip() != head:
        raise ValueError("Release tag must identify HEAD")
    run("git", "verify-tag", tag)
    # git verify-tag writes status to stderr; independently verify the
    # detached archive with the pinned certificate below.
    remote = run("git", "ls-remote", "--tags", "https://github.com/" + REPO + ".git",
                 "refs/tags/" + tag, capture=True).split()
    if not remote or remote[0] != run("git", "rev-parse", tag, capture=True).strip():
        raise ValueError("Remote tag does not match local signed tag")
    notes = ROOT / "docs" / f"release-{version}.md"
    body = notes.read_text()
    import re
    body = re.sub(r"\]\((?!https?://|#)([^)]+)\)",
                  lambda m: f"](https://github.com/{REPO}/blob/{tag}/docs/{m[1]})", body)
    verify()
    archive = ROOT / "dist" / f"ham-lme-{version}-distribution.tar.gz"
    signature = Path(str(archive) + ".asc")
    assets = draft(tag)
    required = {Path(p).name for p in entries if p.startswith("dist/")} | {"SHA256SUMS"}
    if not required <= assets:
        raise ValueError("Wait for CI release packages to finish")
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        home = stage / "gnupg"
        home.mkdir(mode=0o700)
        args = ("gpg", "--no-options", "--homedir", str(home), "--batch",
                "--no-auto-key-retrieve")
        run(*args, "--import", "SIGNING-KEY.asc")
        def authenticate(a, s):
            output = run(*args, "--status-fd", "1", "--verify", str(s), str(a), capture=True)
            valid = [line.split() for line in output.splitlines()
                     if line.startswith("[GNUPG:] VALIDSIG ")]
            if len(valid) != 1 or valid[0][9] != "8" or fingerprint() not in (valid[0][2], valid[0][-1]):
                raise ValueError("Unexpected archive signer")
        authenticate(archive, signature)
        import tarfile
        extracted = stage / "extracted"
        extracted.mkdir()
        with tarfile.open(archive) as tar:
            if sorted(tar.getnames()) != sorted([*entries, "CHECKSUM"]) or not all(m.isfile() for m in tar.getmembers()):
                raise ValueError("Unexpected archive members")
            tar.extractall(extracted, filter="data")
        for name in [*entries, "CHECKSUM"]:
            if digest(extracted / name) != digest(ROOT / name):
                raise ValueError(f"Archive differs from verified checkout: {name}")
        for path in (archive, signature):
            if path.name not in draft(tag):
                run("gh", "release", "upload", tag, str(path), "--repo", REPO)
            run("gh", "release", "download", tag, "--repo", REPO,
                "--pattern", path.name, "--dir", str(stage))
            if digest(stage / path.name) != digest(path):
                raise ValueError(f"Uploaded asset differs: {path.name}; inspect draft manually")
        authenticate(stage / archive.name, stage / signature.name)
        draft(tag)
        note_file = stage / "notes.md"
        note_file.write_text(body + f"\n\n[Recipient verification guide](https://github.com/{REPO}/blob/{tag}/docs/verification.md)\n")
        run("gh", "release", "edit", tag, "--repo", REPO, "--notes-file", str(note_file))
        draft(tag)
    print(f"Verified draft: https://github.com/{REPO}/releases/tag/{tag}")
    print("Review and publish manually. No release was published by this command.")


if __name__ == "__main__":
    prepare()
