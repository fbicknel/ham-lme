"""Exercise release verification with disposable OpenPGP keys."""
import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not shutil.which("gpg"), reason="GPG unavailable")


def run(*args, cwd, env):
    return subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True)


@pytest.fixture
def signed(tmp_path):
    home = tmp_path / "keys"
    home.mkdir(mode=0o700)
    env = dict(os.environ, GNUPGHOME=str(home), LC_ALL="C")
    def gpg(*args):
        result = run("gpg", "--batch", *args, cwd=tmp_path, env=env)
        assert result.returncode == 0, result.stderr
        return result.stdout
    gpg("--pinentry-mode", "loopback", "--passphrase", "",
        "--quick-generate-key", "Test Release <test@example.invalid>",
        "ed25519", "sign", "1d")
    listing = gpg("--with-colons", "--fingerprint", "--list-keys")
    fingerprint = next(line.split(":")[9] for line in listing.splitlines()
                       if line.startswith("fpr:"))
    (tmp_path / "SIGNING-KEY.asc").write_text(gpg("--armor", "--export", fingerprint))
    (tmp_path / "payload.txt").write_text("original\n")
    (tmp_path / "MANIFEST").write_text("MANIFEST\nSIGNING-KEY.asc\npayload.txt\n")
    result = run("bash", str(ROOT / "mkchksum"), "-k", fingerprint,
                 cwd=tmp_path, env=env)
    assert result.returncode == 0, result.stderr
    yield tmp_path, env, fingerprint
    if shutil.which("gpgconf"):
        run("gpgconf", "--kill", "all", cwd=tmp_path, env=env)


@pytest.mark.parametrize("change", ["none", "payload", "missing", "signature",
                                    "fingerprint", "manifest", "key"])
def test_signed_distribution(signed, change):
    path, env, fingerprint = signed
    if change == "payload":
        (path / "payload.txt").write_text("tampered")
    elif change == "missing":
        (path / "payload.txt").unlink()
    elif change == "signature":
        checksum = path / "CHECKSUM"
        checksum.write_text(checksum.read_text().replace("# payload.txt:", "# altered:"))
    elif change == "fingerprint":
        fingerprint = "0" * 40
    elif change == "manifest":
        (path / "MANIFEST").write_text("payload.txt\n")
    elif change == "key":
        (path / "SIGNING-KEY.asc").write_text("not a key")
    result = run("bash", str(ROOT / "vfychksum"), "-k", fingerprint,
                 cwd=path, env=env)
    assert (result.returncode == 0) == (change == "none"), result.stdout + result.stderr
