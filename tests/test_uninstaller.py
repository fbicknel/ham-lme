from pathlib import Path
import os
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def test_uninstaller_syntax():
    subprocess.run(["sh", "-n", str(ROOT / "uninstall.sh")], check=True)


def test_uninstaller_options():
    for option, expected in [("--help", 0), ("--unknown", 2)]:
        result = subprocess.run(["sh", str(ROOT / "uninstall.sh"), option],
                                capture_output=True, text=True)
        assert result.returncode == expected


def test_uninstaller_preserves_data(tmp_path):
    home = tmp_path / "home"
    data = home / ".local/share/ham-lme"
    data.mkdir(parents=True)
    (data / "history").write_text("preserve")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake_id = bin_dir / "id"
    fake_id.write_text("#!/bin/sh\necho 1000\n")
    fake_id.chmod(0o755)
    (bin_dir / "dirname").symlink_to("/usr/bin/dirname")
    (bin_dir / "sh").symlink_to("/bin/sh")
    env = {"HOME": str(home), "PATH": str(bin_dir)}
    for _ in range(2):
        subprocess.run(["/bin/sh", str(ROOT / "uninstall.sh")],
                       env=env, check=True)
    assert (data / "history").read_text() == "preserve"


def test_packaged_uninstaller(monkeypatch):
    import sys
    from ham_lme import uninstall
    calls = []
    monkeypatch.setattr(sys, "argv", ["ham-lme-uninstall", "--realclean"])
    monkeypatch.setattr(uninstall.os, "execvp", lambda *args: calls.append(args))
    uninstall.main()
    assert calls[0][0] == "sh"
    assert calls[0][1][-2:] == ["ham-lme-uninstall", "--realclean"]
    assert "pipx uninstall ham-lme" in calls[0][1][2]
