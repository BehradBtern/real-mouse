"""Runtime hook for the frozen build.

Windows resolves a .pyd's dependencies from the executable directory, not from
the package directory the .pyd lives in. MediaPipe keeps `opencv_world3410.dll`
next to its extension module, so a frozen app must add those directories to the
DLL search path before `mediapipe` is imported.
"""

import os
import sys

_base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
for _sub in ("mediapipe/python", "mediapipe/modules", "cv2", "."):
    _path = os.path.join(_base, _sub)
    if os.path.isdir(_path) and hasattr(os, "add_dll_directory"):
        try:
            os.add_dll_directory(_path)
        except OSError:
            pass
