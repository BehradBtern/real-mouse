"""RealMouse launcher — a small .exe that starts the app with the installed Python.

Why a launcher instead of a fully bundled binary: PyInstaller cannot initialise
MediaPipe's native module on Windows (`DLL load failed while importing
_framework_bindings`), and that happens even for a three-line probe, so it is the
bundler/mediapipe combination and not this project. Bundling OpenCV + MediaPipe
therefore produces a 300 MB folder that does not start.

This launcher is ~8 MB, starts instantly, forwards every CLI argument, and uses
the Python 3.10 environment where mediapipe actually works.

    RealMouse.exe                 # run
    RealMouse.exe --list-cameras  # any flag the app understands
"""

from __future__ import annotations

import os
import subprocess
import sys

FALLBACK_ROOT = r"C:\Users\USER\.openclaw-autoclaw\workspace\ai-virtual-mouse"


def find_root() -> str:
    """The project root is the folder holding this exe, or the known install."""
    if getattr(sys, "frozen", False):
        here = os.path.dirname(os.path.abspath(sys.executable))
    else:
        here = os.path.dirname(os.path.abspath(__file__))
        for _ in range(3):
            here = os.path.dirname(here)
    candidates = [here, FALLBACK_ROOT]
    for candidate in candidates:
        if os.path.exists(os.path.join(candidate, "scripts", "run.py")):
            return candidate
    return here


def main() -> int:
    root = find_root()
    entry = os.path.join(root, "scripts", "run.py")
    if not os.path.exists(entry):
        print("RealMouse: could not find scripts/run.py next to the launcher.")
        print(f"Looked in: {root}")
        input("Press Enter to close...")
        return 2

    python = os.environ.get("REALMOUSE_PYTHON", "py")
    args = [python, "-3.10", entry, *sys.argv[1:]] if python == "py" else [python, entry, *sys.argv[1:]]

    try:
        return subprocess.call(args, cwd=root)
    except FileNotFoundError:
        print("RealMouse: no 'py' launcher found. Install Python 3.10 or set REALMOUSE_PYTHON.")
        input("Press Enter to close...")
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
