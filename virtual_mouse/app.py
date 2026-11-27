"""Live application loop.

    python -m virtual_mouse.app --mode absolute --camera 0

Hotkeys (focus the preview window):
    q / Esc  quit        r  recalibrate        m  mirror
    p        pause       +/-  gain             1/2/3  presets
"""

from __future__ import annotations

import argparse
import time
from dataclasses import replace

from . import hud
from .calibration import derive_thresholds
from .config import Config
from .gestures import HandCoaster, set_fist_ratio
from .pipeline import Pipeline, make_smoother
from .profile import config_overrides_from, load_profile, save_profile, snapshot_for_save
from .tracking import HandTracker, TrackerUnavailable


PRESETS: dict[str, dict] = {
    # maximum steadiness: heavier filter, wider deadband, linear mapping
    "precise": dict(min_cutoff=0.8, beta=0.45, deadband_px=0.50, edge_gamma=1.0),
    # the default: linear mapping, tight tracking, thin deadband
    "balanced": dict(min_cutoff=1.0, beta=0.60, deadband_px=0.35, edge_gamma=1.0),
    # minimal filtering for a good camera and a steady hand
    "fast": dict(min_cutoff=2.0, beta=1.0, deadband_px=0.15, edge_gamma=1.0),
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="virtual-mouse",
        description="Webcam hand tracking that drives the real pointer.",
    )
    parser.add_argument("--camera", type=int, default=None, help="camera index (default 0)")
    parser.add_argument("--list-cameras", action="store_true", help="probe and print the working cameras, then exit")
    parser.add_argument("--mode", choices=["absolute", "relative"], default=None, help="pointer mapping")
    parser.add_argument("--gain", type=float, default=None, help="relative mode gain")
    parser.add_argument("--gamma", type=float, default=None, help="edge gain curve (1.0 = linear)")
    parser.add_argument("--smoothing", choices=sorted(PRESETS), default=None, help="feel preset")
    parser.add_argument("--no-preview", action="store_true", help="run without the preview window")
    parser.add_argument("--no-landmarks", action="store_true", help="hide the hand skeleton")
    parser.add_argument("--dry-run", action="store_true", help="never move the real pointer")
    parser.add_argument("--debug", action="store_true", help="print tracking statistics every 2s")
    parser.add_argument("--model", choices=["lite", "full"], default=None, help="MediaPipe model size (default lite)")
    parser.add_argument("--inference-width", type=int, default=None, help="downscale frames to this width before inference")
    parser.add_argument("--no-failsafe", action="store_true", help="disable the corner failsafe")
    parser.add_argument("--list-presets", action="store_true", help="print the presets and exit")
    parser.add_argument("--calibrate", action="store_true", help="measure your open hand, fist and pinch, then save the thresholds")
    parser.add_argument("--exit-after", type=float, default=None, help="stop cleanly after N seconds (scripting/QA)")
    return parser


def config_from_args(args: argparse.Namespace, base: Config | None = None) -> Config:
    config = base or Config()
    overrides = {
        "camera_index": args.camera,
        "mode": args.mode,
        "relative_gain": args.gain,
        "edge_gamma": args.gamma,
        "show_preview": False if args.no_preview else None,
        "draw_landmarks": False if args.no_landmarks else None,
        "dry_run": True if args.dry_run else None,
        "debug": True if args.debug else None,
        "exit_after": args.exit_after,
        "model_complexity": 1 if args.model == "full" else (0 if args.model == "lite" else None),
        "inference_width": args.inference_width,
        "failsafe": False if args.no_failsafe else None,
    }
    config = config.with_overrides(**overrides)
    if args.smoothing:
        config = config.with_overrides(**PRESETS[args.smoothing])
    return config


def run(config: Config) -> int:
    try:
        tracker = HandTracker(config)
    except TrackerUnavailable as exc:
        print(f"error: {exc}")
        return 2

    pipeline = Pipeline(config)
    paused = False
    fps = 0.0
    last = time.perf_counter()

    # counters for --debug: how often the hand is seen, and how often its
    # anchor falls outside the active box (which is what silently clamps motion)
    frames = 0
    hand_frames = 0
    outside_frames = 0
    coast_frames = 0
    fist_frames = 0
    curl_sum = 0.0
    scroll_at_report = 0
    empty_frames = 0
    coaster = HandCoaster(config.coast_ms)
    report_at = time.perf_counter() + 2.0
    stats_line: str | None = None

    print("virtual-mouse running - press q in the preview to quit")
    print(f"  mode={config.mode}  region={config.region}  smoothing={config.min_cutoff}/{config.beta}")
    started_at = time.perf_counter()

    try:
        while True:
            if config.exit_after and time.perf_counter() - started_at >= config.exit_after:
                print("stopping: --exit-after reached")
                break
            frame, hand, raw = tracker.read()
            if frame is None:
                # A threaded grabber can starve if the driver stalls. Recover
                # instead of dying: reopen the camera, and only give up after
                # a long, repeated failure.
                empty_frames += 1
                if empty_frames == 120:
                    print("warning: no frames for ~2s, reopening the camera")
                    tracker.recover()
                elif empty_frames and empty_frames % 600 == 0:
                    tracker.recover()
                if empty_frames > 1800:
                    print("error: the camera stopped returning frames")
                    return 3
                time.sleep(0.004)
                continue
            empty_frames = 0

            now_ms = time.perf_counter() * 1000.0
            hand, coasted = coaster.update(hand, now_ms)
            if coasted:
                coast_frames += 1

            frames += 1
            if hand is not None:
                hand_frames += 1
                if hand.is_fist():
                    fist_frames += 1
                curl_sum += sum(hand.curl_profile()) / 4.0
                u, v = hand.anchor()
                if (
                    u < config.region_left
                    or u > config.region_right
                    or v < config.region_top
                    or v > config.region_bottom
                ):
                    outside_frames += 1

            if paused:
                intent = pipeline.gestures.update(None, now_ms)
            else:
                intent = pipeline.step(hand, now_ms)

            position = pipeline.mouse.last_position or (
                pipeline.mouse.width // 2,
                pipeline.mouse.height // 2,
            )

            instant = 1.0 / max(1e-6, time.perf_counter() - last)
            last = time.perf_counter()
            fps = instant if fps == 0 else fps * 0.9 + instant * 0.1

            if config.debug and time.perf_counter() >= report_at:
                seen = 100.0 * hand_frames / max(1, frames)
                outside = 100.0 * outside_frames / max(1, hand_frames)
                coasted_pct = 100.0 * coast_frames / max(1, frames)
                fist_pct = 100.0 * fist_frames / max(1, frames)
                curl = curl_sum / max(1, hand_frames)
                scrolls = pipeline.mouse.scroll_notches - scroll_at_report
                scroll_at_report = pipeline.mouse.scroll_notches
                stats_line = (
                    f"hand {seen:3.0f}%   fist {fist_pct:3.0f}%   curl {curl:4.2f}   "
                    f"scroll {scrolls:3d}   db {pipeline.deadband.threshold:.2f}"
                )
                print(
                    f"stats hand={seen:5.1f}% fist={fist_pct:5.1f}% curl={curl:4.2f} "
                    f"scroll={scrolls:3d} coast={coasted_pct:5.1f}% outside_box={outside:5.1f}% "
                    f"fps={fps:5.1f} age={tracker.frame_age_ms:4.0f}ms "
                    f"deadband={pipeline.deadband.threshold:.2f} pos={position}"
                )
                frames = hand_frames = outside_frames = coast_frames = fist_frames = 0
                curl_sum = 0.0
                report_at = time.perf_counter() + 2.0

            if config.show_preview:
                tracker.annotate(frame, raw)
                hud.draw(
                    tracker.cv2,
                    frame,
                    config,
                    intent,
                    position,
                    fps,
                    paused,
                    camera=tracker.index,
                    notice=tracker.active_notice(),
                    stats=stats_line,
                )
                tracker.cv2.imshow("Real Mouse - virtual pointer", frame)

                key = tracker.cv2.waitKey(1) & 0xFF
                if key in (ord("q"), 27):
                    break
                if key == ord("c"):
                    new_index = tracker.cycle_camera()
                    if new_index is not None:
                        config = replace(config, camera_index=new_index)
                        pipeline.config = config
                        print(f"camera={new_index}")
                if key == ord("r"):
                    pipeline.reset()
                    print("recalibrated")
                if key in (ord("["), ord("]")):
                    step = -0.1 if key == ord("[") else 0.1
                    value = pipeline.deadband.set_threshold(pipeline.deadband.threshold + step)
                    tracker.notice = (f"deadband {value:.1f}px", time.perf_counter())
                    print(f"deadband={value:.2f}")
                if key == ord("p"):
                    paused = not paused
                if key == ord("m"):
                    config = replace(config, mirror=not config.mirror)
                    tracker.config = config
                    pipeline.config = config
                    print(f"mirror={config.mirror}")
                if key in (ord("+"), ord("=")):
                    gain = min(6.0, config.relative_gain + 0.1)
                    config = replace(config, relative_gain=gain)
                    pipeline.config = config
                    print(f"gain={gain:.2f}")
                if key in (ord("-"), ord("_")):
                    gain = max(0.4, config.relative_gain - 0.1)
                    config = replace(config, relative_gain=gain)
                    pipeline.config = config
                    print(f"gain={gain:.2f}")
                if key in (ord("1"), ord("2"), ord("3")):
                    name = {ord("1"): "precise", ord("2"): "balanced", ord("3"): "fast"}[key]
                    config = replace(config, **PRESETS[name])
                    pipeline.config = config
                    pipeline.smoother = make_smoother(config)
                    pipeline.deadband.threshold = config.deadband_px
                    print(f"preset={name}")
            else:
                time.sleep(max(0.0, 1.0 / config.target_fps - (time.perf_counter() - last)))

    except KeyboardInterrupt:
        pass
    finally:
        # Keep the settings that took effort to find: camera, deadband, preset.
        try:
            save_profile(snapshot_for_save(config, pipeline.deadband.threshold))
        except Exception:
            pass
        pipeline.mouse.close()
        tracker.close()

    print(
        f"stopped - moves={pipeline.mouse.moves} clicks={pipeline.mouse.clicks} "
        f"scroll={pipeline.mouse.scroll_notches}"
    )
    return 0


def calibrate(config: Config) -> int:
    """Guided three-pose calibration. Returns a process exit code."""
    try:
        tracker = HandTracker(config)
    except TrackerUnavailable as exc:
        print(f"error: {exc}")
        return 2

    cv2 = tracker.cv2
    open_curls: list[float] = []
    fist_curls: list[float] = []
    open_pinches: list[float] = []
    pinch_pinches: list[float] = []

    steps = (
        ("OPEN your hand - palm to the camera", 3.0, "open"),
        ("CLOSE your fist and hold it", 3.0, "fist"),
        ("PINCH index and thumb together", 2.5, "pinch"),
    )

    print("calibration - follow the prompt in the preview window (q to abort)")
    try:
        for title, duration, phase in steps:
            start = time.perf_counter()
            while True:
                frame, hand, raw = tracker.read()
                if frame is None:
                    continue

                elapsed = time.perf_counter() - start
                remaining = max(0.0, duration - elapsed)

                height, width = frame.shape[:2]
                cv2.rectangle(frame, (0, 0), (width, 54), (28, 24, 20), -1)
                cv2.putText(frame, title, (16, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (240, 236, 228), 1, cv2.LINE_AA)
                cv2.putText(
                    frame,
                    f"{remaining:4.1f}s   phase {phase}",
                    (16, 44),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.4,
                    (150, 144, 136),
                    1,
                    cv2.LINE_AA,
                )
                progress = min(1.0, elapsed / duration)
                cv2.rectangle(frame, (0, height - 4), (int(width * progress), height), (168, 70, 28), -1)

                tracker.annotate(frame, raw)
                cv2.imshow("Real Mouse - calibration", frame)
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), 27):
                    print("calibration aborted")
                    return 1

                if hand is not None:
                    mean_curl = sum(hand.curl_profile()) / 4.0
                    if phase == "open":
                        open_curls.append(mean_curl)
                        open_pinches.append(hand.pinch())
                    elif phase == "fist":
                        fist_curls.append(mean_curl)
                    else:
                        pinch_pinches.append(hand.pinch())

                if elapsed >= duration:
                    break
    finally:
        tracker.close()

    result = derive_thresholds(open_curls, fist_curls, open_pinches, pinch_pinches)
    print(
        f"samples: open={len(open_curls)} fist={len(fist_curls)} pinch={len(pinch_pinches)} "
        f"gap={result.gap}"
    )

    if not result.ok:
        print(f"calibration failed: {result.reason}")
        print("keep the previous thresholds; try again with better light and your whole hand in view")
        return 1

    save_profile(result.as_profile())
    set_fist_ratio(result.fist_ratio)
    print(
        f"saved: fist_ratio={result.fist_ratio:.2f} "
        f"pinch_press={result.pinch_press:.2f} pinch_release={result.pinch_release:.2f}"
    )
    print("these are applied automatically on the next start")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.list_presets:
        for name, values in PRESETS.items():
            print(f"{name:9s} {values}")
        return 0

    if args.list_cameras:
        config = config_from_args(args)
        try:
            tracker = HandTracker(config)
        except TrackerUnavailable as exc:
            print(f"error: {exc}")
            return 2
        tracker.release_camera()
        found = tracker.detect_cameras()
        tracker.close()
        print("cameras:", ", ".join(str(i) for i in found) if found else "none")
        return 0

    # Saved settings fill the gaps; anything given on the command line wins.
    saved = load_profile()
    if "fist_ratio" in saved:
        set_fist_ratio(saved["fist_ratio"])
    base = Config().with_overrides(**config_overrides_from(saved))
    config = config_from_args(args, base)

    if args.calibrate:
        return calibrate(config)
    return run(config)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
