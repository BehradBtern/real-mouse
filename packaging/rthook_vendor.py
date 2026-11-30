"""Runtime hook for the frozen app.

MediaPipe's `_framework_bindings.pyd` refuses to initialise when PyInstaller
unpacks it into the archive layout. The workaround: ship `mediapipe` (and the few
pure-python packages it needs) as a normal directory under `_internal/vendor`,
then put that directory on `sys.path` and add MediaPipe's own folder to the DLL
search path. The extension module then loads exactly like it does in a regular
site-packages install.
"""

import os
import sys

_base = getattr(sys, "_MEIPASS", os.path.dirname(sys.path[0]))
_vendor = os.path.join(_base, "vendor")

if os.path.isdir(_vendor) and _vendor not in sys.path:
    sys.path.insert(0, _vendor)

if hasattr(os, "add_dll_directory"):
    for _sub in ("mediapipe/python", "mediapipe/modules", "sounddevice"):
        _path = os.path.join(_vendor, *_sub.split("/"))
        if os.path.isdir(_path):
            try:
                os.add_dll_directory(_path)
            except OSError:
                pass
