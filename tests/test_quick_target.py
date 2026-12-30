"""Keep the local shortcut separate from full regression and release checks."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("make"), "GNU make unavailable")
class TestQuickTarget(unittest.TestCase):
    def test_selection_and_full_suite(self):
        root = Path(__file__).resolve().parents[1]

        def command(target):
            return subprocess.check_output(
                ["make", "--no-print-directory", "-n", target, "PYTHON=python"],
                cwd=root, text=True,
            ).replace("\\", "").split()

        full = command("test")
        self.assertEqual(full, ["python", "-m", "pytest", "-q"])
        quick = command("testquick")
        self.assertEqual(quick[:len(full)], full)
        selected = quick[len(full):]
        self.assertTrue(selected)
        for name in selected:
            self.assertTrue(name.startswith("tests/test_") and (root / name).is_file(), name)
