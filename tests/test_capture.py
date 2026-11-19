"""Latest-frame buffer: the queueing rule behind the capture thread."""

from __future__ import annotations

import time
import unittest

from virtual_mouse.capture import LatestFrame


class TestLatestFrame(unittest.TestCase):
    def test_returns_the_newest_frame(self) -> None:
        buf = LatestFrame()
        buf.put("a", now=time.perf_counter())
        buf.put("b", now=time.perf_counter())
        frame, _ = buf.get()
        self.assertEqual(frame, "b")

    def test_counts_overwritten_frames_as_dropped(self) -> None:
        buf = LatestFrame()
        buf.put("a", now=time.perf_counter())
        buf.put("b", now=time.perf_counter())
        buf.put("c", now=time.perf_counter())
        self.assertEqual(buf.dropped, 2)
        self.assertEqual(buf.written, 3)

    def test_reading_does_not_consume_for_the_next_reader(self) -> None:
        # the frame stays available; only age decides whether it is usable
        buf = LatestFrame()
        now = time.perf_counter()
        buf.put("a", now=now)
        first, _ = buf.get(max_age_ms=1000)
        second, _ = buf.get(max_age_ms=1000)
        self.assertEqual(first, "a")
        self.assertEqual(second, "a")

    def test_stale_frames_are_rejected(self) -> None:
        buf = LatestFrame()
        buf.put("old", now=time.perf_counter() - 1.0)
        frame, age = buf.get(max_age_ms=200)
        self.assertIsNone(frame)
        self.assertGreaterEqual(age, 900.0)

    def test_empty_buffer_is_not_an_error(self) -> None:
        buf = LatestFrame()
        frame, age = buf.get()
        self.assertIsNone(frame)
        self.assertEqual(age, 0.0)

    def test_clear_empties_the_slot(self) -> None:
        buf = LatestFrame()
        buf.put("a", now=time.perf_counter())
        buf.clear()
        self.assertIsNone(buf.get()[0])


if __name__ == "__main__":
    unittest.main()
