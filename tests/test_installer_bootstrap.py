from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def test_installer_shell_syntax():
    subprocess.run(["sh", "-n", str(ROOT / "install.sh")], check=True)


def test_installer_rejects_unknown_option():
    result = subprocess.run(["sh", str(ROOT / "install.sh"), "--invalid"],
                            capture_output=True, text=True)
    assert result.returncode == 2
    assert "Usage:" in result.stderr
