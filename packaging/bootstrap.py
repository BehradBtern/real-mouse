"""Single-file launcher for RealMouse.

A true one-file PyInstaller build cannot carry MediaPipe: the extension module
fails to initialise when it is packed inside the archive *or* extracted to a temp
folder. What does work is the folder build.

So this bootstrapper embeds that folder build as a zip, extracts it once to
%LOCALAPPDATA%\\RealMouse\\app, and starts it. The result is a single .exe you can
copy anywhere; the first run unpacks (~20 s), later runs start immediately.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

APP_VERSION = "2.0.0"
PAYLOAD = "RealMouse-portable.zip"


def app_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "RealMouse" / "app"


def unpack_if_needed() -> Path:
    target = app_dir()
    marker = target / "version.txt"
    if marker.exists() and marker.read_text(encoding="utf-8").strip() == APP_VERSION:
        return target

    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    payload = os.path.join(base, PAYLOAD)
    if not os.path.exists(payload):
        raise FileNotFoundError(payload)

    print(f"RealMouse: unpacking {APP_VERSION} to {target} (one time) ...")
    if target.exists():
        shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(payload) as archive:
        archive.extractall(target)

    marker.write_text(APP_VERSION + "\n", encoding="utf-8")
    return target


def main() -> int:
    try:
        target = unpack_if_needed()
    except Exception as exc:  # noqa: BLE001 - report, don't crash silently
        print(f"RealMouse: could not unpack: {exc}")
        input("Press Enter to close...")
        return 3

    exe = target / "RealMouse.exe"
    if not exe.exists():
        print(f"RealMouse: {exe} is missing after unpacking.")
        input("Press Enter to close...")
        return 2

    try:
        return subprocess.call([str(exe), *sys.argv[1:]])
    except Exception as exc:  # noqa: BLE001
        print(f"RealMouse: could not start the app: {exc}")
        input("Press Enter to close...")
        return 4


if __name__ == "__main__":
    raise SystemExit(main())
