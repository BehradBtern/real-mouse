"""Profile persistence: settings survive a restart, CLI still wins."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from virtual_mouse.config import Config
from virtual_mouse.profile import (
    config_overrides_from,
    load_profile,
    merge_precedence,
    save_profile,
    snapshot_for_save,
)


class ProfileCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / ".real_mouse.json"

    def tearDown(self) -> None:
        self.tmp.cleanup()


class TestRoundTrip(ProfileCase):
    def test_missing_file_is_an_empty_profile(self) -> None:
        self.assertEqual(load_profile(self.path), {})

    def test_save_then_load(self) -> None:
        save_profile({"camera": 2, "deadband_px": 0.45}, self.path)
        loaded = load_profile(self.path)
        self.assertEqual(loaded["camera"], 2)
        self.assertAlmostEqual(loaded["deadband_px"], 0.45)

    def test_save_merges_instead_of_replacing(self) -> None:
        save_profile({"camera": 1}, self.path)
        save_profile({"deadband_px": 0.3}, self.path)
        loaded = load_profile(self.path)
        self.assertEqual(loaded["camera"], 1)
        self.assertAlmostEqual(loaded["deadband_px"], 0.3)

    def test_corrupt_file_is_ignored(self) -> None:
        self.path.write_text("{not json", encoding="utf-8")
        self.assertEqual(load_profile(self.path), {})

    def test_utf8_bom_is_tolerated(self) -> None:
        # PowerShell's `Set-Content -Encoding utf8` writes a BOM on 5.1
        self.path.write_bytes(b'\xef\xbb\xbf{"camera": 1}')
        self.assertEqual(load_profile(self.path), {"camera": 1})

    def test_unknown_keys_are_dropped(self) -> None:
        self.path.write_text(json.dumps({"camera": 0, "evil": "x"}), encoding="utf-8")
        self.assertEqual(load_profile(self.path), {"camera": 0})

    def test_non_numeric_values_are_dropped(self) -> None:
        self.path.write_text(json.dumps({"camera": {"a": 1}, "mode": "relative"}), encoding="utf-8")
        self.assertEqual(load_profile(self.path), {"mode": "relative"})


class TestMapping(unittest.TestCase):
    def test_profile_keys_map_to_config_fields(self) -> None:
        overrides = config_overrides_from({"camera": 2, "model": 1, "deadband_px": 0.5})
        self.assertEqual(overrides["camera_index"], 2)
        self.assertEqual(overrides["model_complexity"], 1)
        self.assertAlmostEqual(overrides["deadband_px"], 0.5)

    def test_cli_beats_profile(self) -> None:
        merged = merge_precedence({"camera_index": 2}, {"camera_index": 0})
        self.assertEqual(merged["camera_index"], 0)

    def test_profile_survives_when_cli_is_silent(self) -> None:
        merged = merge_precedence({"camera_index": 2}, {})
        self.assertEqual(merged["camera_index"], 2)

    def test_snapshot_reflects_live_config(self) -> None:
        payload = snapshot_for_save(Config(camera_index=1, mode="relative"), deadband=0.42)
        self.assertEqual(payload["camera"], 1)
        self.assertEqual(payload["mode"], "relative")
        self.assertAlmostEqual(payload["deadband_px"], 0.42)


if __name__ == "__main__":
    unittest.main()
