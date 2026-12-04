"""Local installer argument validation without network or installation."""
import subprocess
from pathlib import Path

INSTALLER = Path(__file__).resolve().parents[1] / "install.sh"


def test_local_wheel_missing_argument():
    result = subprocess.run(["sh", str(INSTALLER), "--local-wheel"], capture_output=True)
    assert result.returncode == 2


def test_local_wheel_missing_file(tmp_path):
    result = subprocess.run(
        ["sh", str(INSTALLER), "--no-setup", "--local-wheel", str(tmp_path / "missing.whl")],
        capture_output=True,
    )
    assert result.returncode == 1
    assert b"Local wheel not found" in result.stderr


def test_local_wheel_empty_argument():
    result = subprocess.run(["sh", str(INSTALLER), "--local-wheel", ""], capture_output=True)
    assert result.returncode == 2
