"""Turn a few seconds of your hand into thresholds.

The default thresholds were chosen from logs, not from your hand: `FIST_RATIO`
1.55 while your measured fist sat at 0.37, `pinch_press` 0.50 while a natural
pinch might bottom out at 0.62. Calibration trades one 6-second guided session
for thresholds derived from your own geometry.

Everything here is pure maths on collected samples so it can be tested without a
camera; the app owns the interaction.
"""

from __future__ import annotations

from dataclasses import dataclass, field

DEFAULT_FIST_RATIO = 1.55
DEFAULT_PRESS = 0.50
DEFAULT_RELEASE = 0.72
MIN_CURL_GAP = 0.05


def clamp(value: float, low: float, high: float) -> float:
    return low if value < low else high if value > high else value


@dataclass
class CalibrationResult:
    fist_ratio: float
    pinch_press: float
    pinch_release: float
    ok: bool
    reason: str = ""
    gap: float = 0.0
    spread: dict[str, float] = field(default_factory=dict)

    def as_profile(self) -> dict[str, float]:
        return {
            "fist_ratio": round(self.fist_ratio, 3),
            "pinch_press": round(self.pinch_press, 3),
            "pinch_release": round(self.pinch_release, 3),
        }


def derive_thresholds(
    open_curls: list[float],
    fist_curls: list[float],
    open_pinches: list[float],
    pinch_pinches: list[float],
) -> CalibrationResult:
    """Derive thresholds from observed poses.

    `*_curls` are the mean fingertip-to-wrist distance (hand-size units) while
    the hand is open / closed; `*_pinches` are index-thumb distances while the
    hand is relaxed / pinching.
    """
    defaults = CalibrationResult(
        fist_ratio=DEFAULT_FIST_RATIO,
        pinch_press=DEFAULT_PRESS,
        pinch_release=DEFAULT_RELEASE,
        ok=False,
    )

    if not open_curls or not fist_curls:
        defaults.reason = "not enough frames with the hand visible"
        return defaults

    open_min = min(open_curls)
    fist_max = max(fist_curls)
    gap = open_min - fist_max

    # A fist that reads as open (or vice versa) cannot be separated.
    if gap < MIN_CURL_GAP:
        defaults.reason = "the open hand and the fist looked the same"
        defaults.gap = round(gap, 3)
        defaults.fist_ratio = clamp(fist_max + 0.15, 1.05, 1.95)
        return defaults

    # The midpoint maximises the margin on both sides.
    fist_ratio = clamp((fist_max + open_min) / 2.0, 1.05, 1.95)

    if pinch_pinches:
        press = clamp(min(pinch_pinches) + 0.10, 0.25, 0.70)
    else:
        press = DEFAULT_PRESS

    if open_pinches:
        release = clamp((press + min(open_pinches)) / 2.0, press + 0.12, 1.25)
    else:
        release = clamp(press + 0.22, press + 0.12, 1.25)

    if release <= press:
        release = clamp(press + 0.12, 0.0, 1.3)

    return CalibrationResult(
        fist_ratio=fist_ratio,
        pinch_press=press,
        pinch_release=release,
        ok=True,
        gap=round(gap, 3),
        spread={
            "open_min": round(open_min, 3),
            "fist_max": round(fist_max, 3),
            "pinch_min": round(min(pinch_pinches), 3) if pinch_pinches else 0.0,
        },
    )
