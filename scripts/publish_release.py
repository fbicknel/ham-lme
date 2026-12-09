"""Prepare an existing GitHub draft; never publish or overwrite assets."""
import hashlib
import json
import re
import posixpath
import subprocess
from pathlib import Path
import tempfile

from release_local import ROOT, manifest, fingerprint, preflight, verify, run

REPO = "fbicknel/ham-lme"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def draft_unavailable(tag, reason):
    """Report the observed prerequisite failure without assuming CI is pending."""
    workflow = f"https://github.com/{REPO}/actions/workflows/release.yml"
    try:
        runs = json.loads(run("gh", "run", "list", "--repo", REPO,
                              "--workflow", "release.yml", "--branch", tag,
                              "--event", "push", "--limit", "1",
                              "--json", "status,conclusion,url", capture=True))
    except (subprocess.CalledProcessError, OSError, ValueError):
        runs = []
        status = "Could not determine CI status; check GitHub CLI authentication, permissions and connectivity."
    else:
        if not runs:
            status = "No matching CI run found; check workflow dispatch and repository access."
        elif runs[0]["status"] != "completed":
            status = "Release packages CI is not yet complete."
        elif runs[0]["conclusion"] != "success":
            status = f"Release packages CI concluded: {runs[0]['conclusion']}. Investigate the run before retrying."
        else:
            status = "Release packages CI succeeded; inspect the draft, asset availability and your release permissions."
        if runs:
            workflow = runs[0]["url"]
    raise SystemExit(
        f"Release preparation stopped: {tag}: {reason}.\\n"
        f"{status}\\n"
        f"Check Release packages: {workflow}\\n"
        "Once CI succeeds and the stable draft and assets are accessible, retry make publish."
    )


def draft_info(tag):
    result = subprocess.run(
        ["gh", "release", "view", tag, "--repo", REPO,
         "--json", "isDraft,isPrerelease,tagName,assets,body"],
        cwd=ROOT, text=True, capture_output=True)
    if result.returncode:
        error = result.stderr.strip()
        if result.returncode == 1 and error == "release not found":
            draft_unavailable(tag, "draft not found or not accessible")
        raise SystemExit(
            f"GitHub CLI release lookup failed (exit {result.returncode}): "
            f"{error or 'no diagnostic returned'}")
    data = json.loads(result.stdout)
    if not data["isDraft"] or data["isPrerelease"] or data["tagName"] != tag:
        raise ValueError("Expected an existing stable draft; published releases are untouched")
    return data


def draft(tag):
    return {asset["name"] for asset in draft_info(tag)["assets"]}


def require_signature(status, *, sha256=False):
    records = [line.split() for line in status.splitlines() if line.startswith("[GNUPG:] ")]
    valid = [row for row in records if row[1] == "VALIDSIG"]
    rejected = {"BADSIG", "ERRSIG", "EXPSIG", "EXPKEYSIG", "REVKEYSIG", "KEYEXPIRED",
                "SIGEXPIRED", "KEYREVOKED", "NO_PUBKEY", "NODATA", "FAILURE", "ERROR"}
    if (len(valid) != 1 or len(valid[0]) < 12 or valid[0][-1] != fingerprint()
            or (sha256 and valid[0][9] != "8") or any(row[1] in rejected for row in records)):
        raise ValueError("Unexpected or invalid release signature")


def verify_ci(stage, names):
    checks = {}
    for line in (stage / "SHA256SUMS").read_text().splitlines():
        match = re.fullmatch(r"([0-9a-fA-F]{64}) [ *](.+)", line)
        if not match or match[2] not in names or match[2] in checks:
            raise ValueError("Unexpected CI checksum entry")
        checks[match[2]] = match[1].lower()
    if set(checks) != names or any(digest(stage / name) != value for name, value in checks.items()):
        raise ValueError("CI package checksum verification failed")


BEGIN = "<!-- ham-lme curated notes begin -->"
END = "<!-- ham-lme curated notes end -->"


def merge_notes(existing, curated):
    if BEGIN in existing or END in existing:
        if existing.count(BEGIN) != 1 or existing.count(END) != 1 or existing.index(BEGIN) > existing.index(END):
            raise ValueError("Malformed curated notes markers")
        start, end = existing.index(BEGIN), existing.index(END) + len(END)
        return existing[:start] + BEGIN + "\n" + curated.rstrip() + "\n" + END + existing[end:]
    return BEGIN + "\n" + curated.rstrip() + "\n" + END + "\n\n" + existing



def prepare():
    preflight()
    version, entries = manifest()
    tag = "v" + version
    head = run("git", "rev-parse", "HEAD", capture=True).strip()
    ref = "refs/tags/" + tag
    result = subprocess.run(
        ["git", "show-ref", "--verify", "--quiet", ref], cwd=ROOT)
    if result.returncode == 1:
        raise SystemExit(
            f"Release preparation failed: local release tag {tag} is missing.\n\n"
            "Create and verify the signed tag, then push it to origin:\n"
            f'  git tag -s {tag} -m "Release {tag}"\n'
            f"  git tag -v {tag}\n"
            f"  git push origin {tag}\n\n"
            "Wait for Release packages CI to complete before retrying make publish."
        )
    result.check_returncode()
    if run("git", "rev-parse", ref + "^{commit}", capture=True).strip() != head:
        raise ValueError("Release tag must identify HEAD")
    remote = run("git", "ls-remote", "--tags", "https://github.com/" + REPO + ".git",
                 "refs/tags/" + tag, capture=True).split()
    if not remote or remote[0] != run("git", "rev-parse", tag, capture=True).strip():
        raise ValueError("Remote tag does not match local signed tag")
    required = {Path(p).name for p in entries if p.startswith("dist/")} | {"SHA256SUMS"}
    missing = required - draft(tag)
    if missing:
        draft_unavailable(tag, "draft missing CI assets: " + ", ".join(sorted(missing)))
    notes = ROOT / "docs" / f"release-{version}.md"
    body = notes.read_text()
    body = re.sub(r"\]\((?![a-zA-Z][a-zA-Z0-9+.-]*:|#|/)([^)]+)\)",
                  lambda m: f"](https://github.com/{REPO}/blob/{tag}/{posixpath.normpath('docs/' + m[1])})", body)
    verify()
    archive = ROOT / "dist" / f"ham-lme-{version}-distribution.tar.gz"
    signature = Path(str(archive) + ".asc")
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        home = stage / "gnupg"
        home.mkdir(mode=0o700)
        args = ("gpg", "--no-options", "--homedir", str(home), "--batch",
                "--no-auto-key-retrieve")
        run(*args, "--import", "SIGNING-KEY.asc")
        # Git emits raw GPG status on stderr. Use only the committed certificate.
        import os
        env = dict(os.environ, GNUPGHOME=str(home))
        result = subprocess.run(["git", "-c", "gpg.format=openpgp", "-c", "gpg.program=gpg",
                                 "verify-tag", "--raw", tag], cwd=ROOT, env=env,
                                text=True, stderr=subprocess.PIPE, check=True)
        require_signature(result.stderr)
        def authenticate(a, s):
            output = run(*args, "--status-fd", "1", "--verify", str(s), str(a), capture=True)
            require_signature(output, sha256=True)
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
        def download(name, directory):
            run("gh", "release", "download", tag, "--repo", REPO,
                "--pattern", name, "--dir", str(directory))
        ci = stage / "ci"
        ci.mkdir()
        for name in sorted(required):
            download(name, ci)
        verify_ci(ci, required - {"SHA256SUMS"})
        # Check both existing assets before any upload.
        existing = draft(tag)
        for path in (archive, signature):
            if path.name in existing:
                download(path.name, stage)
                if digest(stage / path.name) != digest(path):
                    raise ValueError(f"Existing asset differs: {path.name}; inspect draft manually")
                (stage / path.name).unlink()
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
        note_file.write_text(merge_notes(draft_info(tag)["body"] or "", body + f"\n\n[Recipient verification guide](https://github.com/{REPO}/blob/{tag}/docs/verification.md)\n"))
        run("gh", "release", "edit", tag, "--repo", REPO, "--notes-file", str(note_file))
        draft(tag)
    print(f"Verified draft: https://github.com/{REPO}/releases/tag/{tag}")
    print("Review and publish manually. No release was published by this command.")


if __name__ == "__main__":
    prepare()
