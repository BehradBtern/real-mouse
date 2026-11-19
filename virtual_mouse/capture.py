"""Threaded capture with a single-slot latest-frame buffer.

Why this exists: ``cap.read()`` on a webcam returns *buffered* frames. If the
inference loop is slower than the camera, every read hands back an old frame, so
the pointer is always showing the past and the buffer keeps growing. A grabber
thread that always keeps only the newest frame removes that queue entirely: the
inference loop gets the freshest picture available, and stale frames are dropped
instead of processed.

The buffer is separated from the thread so the queueing rule can be unit-tested
without a camera.
"""

from __future__ import annotations

import threading
import time
from typing import Any


class LatestFrame:
    """One-slot buffer: writes overwrite, reads take the newest frame."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._frame: Any | None = None
        self._stamp = 0.0
        self.written = 0
        self.dropped = 0

    def put(self, frame: Any, now: float | None = None) -> None:
        with self._lock:
            if self._frame is not None:
                self.dropped += 1  # the previous frame was never consumed
            self._frame = frame
            self._stamp = time.perf_counter() if now is None else now
            self.written += 1

    def get(self, max_age_ms: float = 400.0) -> tuple[Any | None, float]:
        """Return (frame, age_ms). A frame older than `max_age_ms` is discarded."""
        with self._lock:
            frame = self._frame
            stamp = self._stamp
        if frame is None:
            return None, 0.0
        age_ms = (time.perf_counter() - stamp) * 1000.0
        if age_ms > max_age_ms:
            return None, age_ms
        return frame, age_ms

    def clear(self) -> None:
        with self._lock:
            self._frame = None
            self._stamp = 0.0


class FrameGrabber(threading.Thread):
    """Continuously drains the camera into a LatestFrame buffer."""

    def __init__(self, capture: Any, buffer: LatestFrame, name: str = "frame-grabber") -> None:
        super().__init__(name=name, daemon=True)
        self._capture = capture
        self._buffer = buffer
        # NOTE: not `_stop` — threading.Thread owns that name and join() calls it.
        self._halt = threading.Event()
        self.reads = 0
        self.failures = 0

    def run(self) -> None:  # pragma: no cover - exercised live, not in unit tests
        while not self._halt.is_set():
            try:
                ok, frame = self._capture.read()
            except Exception:
                self.failures += 1
                time.sleep(0.01)
                continue
            if ok and frame is not None:
                self.reads += 1
                self._buffer.put(frame)
            else:
                self.failures += 1
                time.sleep(0.005)

    def stop(self) -> None:
        self._halt.set()
        self.join(timeout=1.0)
