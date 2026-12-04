"""Launch the packaged uninstaller independently of its own environment."""
import os
from importlib.resources import files
import sys


def main(argv=None):
    # Load the complete script before the package manager removes this wheel.
    script = files("ham_lme").joinpath("uninstall.sh").read_text(encoding="utf-8")
    os.execvp("sh", ["sh", "-c", script, "ham-lme uninstall", *(sys.argv[1:] if argv is None else argv)])
