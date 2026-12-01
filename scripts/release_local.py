"""Local release orchestration; no network publication or Git mutation."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_KEY = "BF3D477CBF25853AC9AB77FFE3776DA97E689D63"


def run(*args, capture=False, cwd=ROOT):
    return subprocess.run(args, cwd=cwd, check=True, text=True,
                          stdout=subprocess.PIPE if capture else None).stdout


def manifest(root=ROOT):
    version = tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"]
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Expected a stable numeric release version")
    entries = [line for line in (root / "MANIFEST").read_text().splitlines()
               if line.strip() and not line.lstrip().startswith("#")]
    required = {"MANIFEST", "SIGNING-KEY.asc", "install.sh", "vfychksum",
                "README.md", "docs/verification.md",
                f"dist/ham_lme-{version}-py3-none-any.whl",
                f"dist/ham_lme-{version}.tar.gz"}
    if len(entries) != len(set(entries)) or set(entries) != required:
        raise ValueError("MANIFEST must contain the expected literal release paths")
    return version, entries


def fingerprint():
    key = os.environ.get("SIGNING_KEY", DEFAULT_KEY).upper()
    if not re.fullmatch(r"[0-9A-F]{40}", key):
        raise ValueError("SIGNING_KEY must be a full primary fingerprint")
    return key


def preflight():
    manifest()
    fingerprint()
    if run("git", "status", "--porcelain", capture=True).strip():
        raise ValueError("Release requires a clean working tree")
    # The committed public certificate must match; never rewrite it silently.
    with tempfile.TemporaryDirectory() as home:
        args = ("gpg", "--no-options", "--homedir", home, "--batch")
        run(*args, "--import", "SIGNING-KEY.asc")
        listing = run(*args, "--with-colons", "--fingerprint", "--list-keys", capture=True)
        primary = []
        pending = False
        for line in listing.splitlines():
            fields = line.split(":")
            if fields[0] == "pub":
                pending = True
            elif fields[0] == "fpr" and pending:
                primary.append(fields[9])
                pending = False
        if primary != [fingerprint()]:
            raise ValueError("Committed public certificate does not match SIGNING_KEY")


def verify():
    manifest()
    run("bash", "./vfychksum", "-k", fingerprint())


def checksum():
    manifest()
    (ROOT / "CHECKSUM").unlink(missing_ok=True)
    run("bash", "./mkchksum", "-k", fingerprint())
    verify()


def bundle():
    version, entries = manifest()
    verify()
    destination = ROOT / "dist" / f"ham-lme-{version}-distribution.tar.gz"
    signature = Path(str(destination) + ".asc")
    if destination.exists() or signature.exists():
        raise ValueError("Bundle already exists; use make clean for a fresh release")
    with tempfile.TemporaryDirectory(dir=ROOT / "dist") as tmp:
        stage = Path(tmp)
        archive = stage / destination.name
        sig = stage / signature.name
        with tarfile.open(archive, "w:gz") as tar:
            for name in [*entries, "CHECKSUM"]:
                path = ROOT / name
                if not path.is_file() or path.is_symlink() or path.resolve() != path:
                    raise ValueError(f"Not a regular distribution file: {name}")
                tar.add(path, arcname=name, recursive=False)
        run("gpg", "--armor", "--digest-algo", "SHA256", "--local-user",
            fingerprint(), "--output", str(sig), "--detach-sign", str(archive))
        # Authenticate with only the committed public certificate.
        home = stage / "gnupg"
        home.mkdir(mode=0o700)
        args = ("gpg", "--no-options", "--homedir", str(home), "--batch",
                "--no-auto-key-retrieve")
        run(*args, "--import", "SIGNING-KEY.asc")
        status = run(*args, "--status-fd", "1", "--verify", str(sig), str(archive), capture=True)
        valid = [line.split() for line in status.splitlines()
                 if line.startswith("[GNUPG:] VALIDSIG ")]
        if len(valid) != 1 or valid[0][9] != "8" or fingerprint() not in (valid[0][2], valid[0][-1]):
            raise ValueError("Unexpected archive signer or digest")
        if any(line.split()[1] in {"BADSIG", "ERRSIG", "EXPSIG", "EXPKEYSIG",
                                   "REVKEYSIG", "KEYEXPIRED", "SIGEXPIRED", "KEYREVOKED"}
               for line in status.splitlines() if line.startswith("[GNUPG:] ")):
            raise ValueError("Invalid archive signature")
        extracted = stage / "extracted"
        extracted.mkdir(mode=0o700)
        with tarfile.open(archive) as tar:
            if tar.getnames() != [*entries, "CHECKSUM"]:
                raise ValueError("Unexpected archive contents")
            tar.extractall(extracted, filter="data")
        run("bash", "./vfychksum", "-k", fingerprint(), cwd=extracted)
        # Both files have been verified before either is published locally.
        try:
            sig.rename(signature)
            archive.rename(destination)
        except OSError:
            signature.unlink(missing_ok=True)
            raise
    print(f"Verified local distribution: {destination.relative_to(ROOT)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("manifest", "preflight", "checksum", "verify", "bundle"))
    args = parser.parse_args()
    try:
        globals()[args.action]()
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Release failed: {exc}\n")


if __name__ == "__main__":
    main()
