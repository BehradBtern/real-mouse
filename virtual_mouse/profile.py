"""Persisted user profile: the settings worth keeping between runs.

The app changes state as you use it — you switch cameras, nudge the deadband,
pick a preset. Without this, every launch starts from the defaults and you redo
the same tuning. The profile lives in `%USERPROFILE%\\.real_mouse.json` and only
holds values the CLI did not explicitly override.

The module is deliberately free of cv2/mediapipe so it can be unit-tested.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

PROFILE_NAME = ".real_mouse.json"

# profile key -> Config field
PROFILE_TO_CONFIG = {
    "camera": "camera_index",
    "deadband_px": "deadband_px",
    "mode": "mode",
    "model": "model_complexity",
    "min_cutoff": "min_cutoff",
    "beta": "beta",
    "pinch_press": "pinch_press",
    "pinch_release": "pinch_release",
}

# Keys that are not Config fields but still belong to the saved profile
EXTRA_KEYS = {"fist_ratio"}

# Config field -> profile key, for saving
CONFIG_TO_PROFILE = {v: k for k, v in PROFILE_TO_CONFIG.items()}


def profile_path() -> Path:
    home = os.environ.get("USERPROFILE") or str(Path.home())
    return Path(home) / PROFILE_NAME


def load_profile(path: Path | None = None) -> dict[str, Any]:
    """Read the profile. A missing or corrupt file is simply an empty profile."""
    target = path or profile_path()
    try:
        # utf-8-sig: Windows tools (PowerShell, Notepad) happily write a BOM,
        # and json.loads refuses it.
        data = json.loads(target.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}

    clean: dict[str, Any] = {}
    for key in list(PROFILE_TO_CONFIG) + sorted(EXTRA_KEYS):
        if key in data and isinstance(data[key], (int, float, str)):
            clean[key] = data[key]
    return clean


def save_profile(updates: dict[str, Any], path: Path | None = None) -> dict[str, Any]:
    """Merge `updates` into the profile and write it. Never raises."""
    target = path or profile_path()
    merged = load_profile(target)
    for key, value in updates.items():
        if (key in PROFILE_TO_CONFIG or key in EXTRA_KEYS) and isinstance(value, (int, float, str)):
            merged[key] = value
    try:
        target.write_text(json.dumps(merged, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except OSError:
        pass
    return merged


def config_overrides_from(profile: dict[str, Any]) -> dict[str, Any]:
    """Translate profile keys into Config field names."""
    out: dict[str, Any] = {}
    for key, value in profile.items():
        field = PROFILE_TO_CONFIG.get(key)
        if field:
            out[field] = value
    return out


def merge_precedence(
    profile_overrides: dict[str, Any],
    cli_overrides: dict[str, Any],
) -> dict[str, Any]:
    """CLI wins over the profile; the profile wins over defaults."""
    merged = dict(profile_overrides)
    merged.update(cli_overrides)
    return merged


def snapshot_for_save(config: Any, deadband: float | None = None) -> dict[str, Any]:
    """Build the profile payload from a live Config (and the runtime deadband)."""
    payload: dict[str, Any] = {
        "camera": int(getattr(config, "camera_index", 0)),
        "mode": str(getattr(config, "mode", "absolute")),
        "model": int(getattr(config, "model_complexity", 0)),
        "min_cutoff": float(getattr(config, "min_cutoff", 1.0)),
        "beta": float(getattr(config, "beta", 0.35)),
    }
    if deadband is not None:
        payload["deadband_px"] = round(float(deadband), 2)
    return payload
