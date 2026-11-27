"""Calibration maths: three poses in, two thresholds out."""

from __future__ import annotations

import unittest

from virtual_mouse import gestures
from virtual_mouse.calibration import (
    DEFAULT_FIST_RATIO,
    DEFAULT_PRESS,
    DEFAULT_RELEASE,
    derive_thresholds,
)
from virtual_mouse.gestures import set_fist_ratio


class TestDerive(unittest.TestCase):
    def test_clean_separation_puts_the_threshold_in_the_middle(self) -> None:
        result = derive_thresholds(
            open_curls=[2.05, 2.10, 2.00],
            fist_curls=[0.95, 1.05, 1.00],
            open_pinches=[0.95, 1.00, 0.90],
            pinch_pinches=[0.18, 0.20, 0.16],
        )
        self.assertTrue(result.ok)
        # midpoint between the widest fist (1.05) and the tightest open hand (2.00)
        self.assertAlmostEqual(result.fist_ratio, 1.525, places=2)
        self.assertGreater(result.fist_ratio, 1.05)
        self.assertLess(result.fist_ratio, 2.00)

    def test_press_sits_just_above_the_tightest_pinch(self) -> None:
        result = derive_thresholds([2.0], [1.0], [0.95], [0.18, 0.22])
        self.assertAlmostEqual(result.pinch_press, 0.28, places=2)

    def test_release_sits_between_press_and_the_open_hand(self) -> None:
        result = derive_thresholds([2.0], [1.0], [0.95], [0.18])
        self.assertGreater(result.pinch_release, result.pinch_press)
        self.assertLess(result.pinch_release, 0.95)

    def test_missing_samples_fall_back_to_defaults(self) -> None:
        result = derive_thresholds([], [], [], [])
        self.assertFalse(result.ok)
        self.assertEqual(result.fist_ratio, DEFAULT_FIST_RATIO)
        self.assertEqual(result.pinch_press, DEFAULT_PRESS)
        self.assertEqual(result.pinch_release, DEFAULT_RELEASE)

    def test_indistinguishable_poses_are_rejected(self) -> None:
        # a fist that measures the same as an open hand cannot be separated
        result = derive_thresholds([1.50, 1.55], [1.48, 1.52], [], [])
        self.assertFalse(result.ok)
        self.assertIn("looked the same", result.reason)

    def test_thresholds_stay_inside_sane_bounds(self) -> None:
        result = derive_thresholds([5.0], [0.1], [3.0], [0.01])
        self.assertLessEqual(result.fist_ratio, 1.95)
        self.assertGreaterEqual(result.pinch_press, 0.25)
        self.assertLessEqual(result.pinch_release, 1.25)

    def test_no_pinch_samples_keep_a_usable_press(self) -> None:
        result = derive_thresholds([2.0], [1.0], [0.9], [])
        self.assertTrue(result.ok)
        self.assertEqual(result.pinch_press, DEFAULT_PRESS)


class TestRuntimeOverride(unittest.TestCase):
    def test_set_fist_ratio_clamps_and_applies(self) -> None:
        # read the module attribute: a `from ... import FIST_RATIO` snapshot would
        # not see the rebinding that set_fist_ratio performs
        original = gestures.FIST_RATIO
        try:
            self.assertEqual(set_fist_ratio(1.42), 1.42)
            self.assertEqual(gestures.FIST_RATIO, 1.42)
            self.assertEqual(set_fist_ratio(99), 1.95)
            self.assertEqual(set_fist_ratio(-5), 1.05)
        finally:
            set_fist_ratio(original)


if __name__ == "__main__":
    unittest.main()
