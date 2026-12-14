# Real Mouse - webcam hand tracking that behaves like a pointer

This is the project from that single-file script, rebuilt as a pointer engine you can
actually use: camera in, real cursor out. No magic, no cloud, no model downloads beyond
MediaPipe's bundled hand model.

```
landmarks → gesture engine → mapper → One-Euro filter → deadband → sub-pixel → OS pointer
```

The original `virtual_mouse.py` moved the cursor, but it did not *feel* like a mouse.
Six things were wrong, and each one is addressed by a specific piece of this code:

| Symptom in the old script | Cause | Fix here |
| --- | --- | --- |
| Cursor trembles while your hand is still | `prev + (target - prev) / 5` never converges | One-Euro filter + 0.4px deadband + sub-pixel accumulation |
| Fast moves lag behind your finger | fixed smoothing constant | filter cutoff rises with speed (`beta`) |
| Every pinch drags the cursor ~480px | the index *tip* moves towards the thumb | pinch-invariant anchor (index knuckle + first joint) |
| One pinch fires 3-6 clicks | a bare `distance < 0.04` threshold | hand-size normalization + Schmitt trigger + stable frames + release guard |
| Making a fist clicks first, scrolls second | fist check ran after the click branch | fist takes priority; clicks are suppressed from the first closed frame |
| Holding a pinch dragged the cursor | pinch held the left button down | clicks are atomic and latched: one pinch = one click, never a drag |
| A sideways fist stopped scrolling | fist tested with screen-space `tip.y > pip.y` | fist tested by fingertip distance to the wrist (rotation-invariant) |
| Losing your hand leaves the mouse button down | no state machine | 320ms hold, then a forced release |

## Install

```bash
python -m pip install -r requirements.txt
python scripts/run.py
```

`mediapipe` publishes wheels for CPython 3.9-3.12. On 3.13+ install into 3.12 and run with it:

```bash
py -3.12 -m pip install -r requirements.txt
py -3.12 scripts/run.py
```

Run without touching the real pointer (safe demo):

```bash
python scripts/run.py --dry-run
```

Settings persist between runs in `%USERPROFILE%\.real_mouse.json` — camera, deadband,
preset curve. Command-line flags still win over the saved values, and `--exit-after N`
stops cleanly after N seconds (handy for scripting or a quick smoke test).

## Run as an .exe (Windows)

**One file, no Python installed — `RealMouse-portable.exe` (143 MB).** Copy it anywhere,
double-click it, or pass flags:

```powershell
.\RealMouse-portable.exe
.\RealMouse-portable.exe --calibrate
.\RealMouse-portable.exe --list-cameras
```

First launch unpacks to `%LOCALAPPDATA%\RealMouse\app` (~20 s, one time); every later
launch starts in ~1.5 s. Verified on this machine: `--list-cameras` returns
`cameras: 0, 2`, and a live run holds 43-56 fps with a 10-31 ms frame age.

**Or the 6 MB launcher** — `RealMouse.exe` in the project root — which starts
`scripts/run.py` with an installed Python 3.10. Faster to rebuild; needs the environment.

### Why the single file is a bootstrapper

A one-file PyInstaller build cannot carry MediaPipe: `_framework_bindings.pyd` fails
with "DLL initialization routine failed" both when packed inside the archive *and* when
extracted to a temp folder. The **folder** build works, because the `.pyd` then sits in a
real directory with `opencv_world3410.dll` beside it.

So the build is two stages (`scripts\build_exe.ps1`):

1. freeze the folder build with `--exclude-module mediapipe`, then copy MediaPipe and its
   pure-python dependencies into `_internal\vendor`;
2. zip that folder, embed the zip in a small bootstrapper, and ship the result as one exe.

Nuitka was tried as an alternative and failed twice: 4.4 trips a C-backend bug against
MSVC 2019 (`error C2086: _kw_list_get_data redefinition`) and 2.4 rejects `/` inside
`--include-data-dir` on Windows.

## Calibrate it to your hand

```bash
python scripts/run.py --calibrate
```

Three prompts — open hand, fist, pinch, 8 seconds total. The thresholds come from your
own geometry: `fist_ratio` is placed midway between your widest-fist reading and your
tightest open hand, `pinch_press` just above your tightest pinch, `pinch_release`
halfway to your relaxed hand. They are written to the profile and used on every later
start. If it cannot see enough of your hand it says so and keeps the previous values
rather than saving a bad guess.

## Gestures

| Gesture | Action |
| --- | --- |
| Move your hand inside the box | pointer follows |
| Index + thumb pinch | left click (one pinch = one click, no drag mode) |
| Middle + thumb pinch, index extended | right click (350ms cooldown) |
| Closed fist + raise/lower | scroll joystick: hold the fist high to scroll up, low to scroll down, neutral to stop |
| Open your hand / leave the frame | nothing is held, nothing sticks |

Hotkeys in the preview: `q` quit · `c` switch camera · `r` recalibrate · `m` mirror · `p` pause ·
`[` / `]` deadband · `1` precise · `2` balanced · `3` fast. Add `--debug` to log detection
rate, coast rate and how often your hand leaves the active box every two seconds.

See which cameras actually work (probes indices 0-4 and reports the ones that
deliver frames):

```bash
python scripts/run.py --list-cameras
# cameras: 0, 1, 2
```

`c` cycles through them live - 0 → 1 → 2 → 0. The first press takes a moment
because the tracker has to release the device before it can probe; after that the
list is cached. The status panel always shows the camera in use (`cam1`).

## Modes

- **absolute** (default) - the cursor is where your hand is inside the active box. Predictable:
  the mapping is linear (`edge_gamma=1.0`), so the same hand movement always produces the same
  cursor movement. A wider box means a lower gain, which is what makes fine aiming possible.
- **relative** - the cursor moves by hand delta × `relative_gain`, like an air trackpad.
  Steadier on noisy webcams and unlimited reach: `--mode relative --gain 2.2`.

## Performance

The camera is drained by a grabber thread into a one-slot buffer, so inference
always works on the newest frame instead of a queue of stale ones. Measured on
this machine (640x480, one hand, `--debug`):

| model | fps | frame age |
| --- | --- | --- |
| `--model lite` (default) | 43-45 | 13-59 ms |
| `--model full` | 32-34 | 29-59 ms |

`--inference-width 480` shaves ~3% off inference time (`14.8 -> 14.4 ms`); 640 is
kept by default because landmark precision at a distance matters more than 3%.
The threaded capture alone took the loop from 30 fps to 44 fps and cut the frame
age from a full buffer to single-digit milliseconds.

## Tuning

Everything lives in `virtual_mouse/config.py` and can be overridden from the CLI.

| Field | Default | What it changes |
| --- | --- | --- |
| `region_*` | 0.10 / 0.90 / 0.10 / 0.90 | the active box inside the camera frame |
| `edge_gamma` | 1.0 | 1.0 = linear and predictable; below 1 adds gain near the borders |
| `min_cutoff` | 1.0 | filter base frequency - lower is smoother and laggier |
| `beta` | 0.60 | how fast the filter opens up with speed (0..1 dial) |
| `deadband_px` | 0.35 | movement below this is discarded |
| `pinch_press` / `pinch_release` | 0.50 / 0.72 | click hysteresis, normalized by hand size |
| `right_pinch_press` / `right_pinch_release` | 0.45 / 0.65 | middle-finger pinch for the right button |
| `stable_frames` | 1 | frames a pinch must hold before it counts |
| `click_guard_ms` | 150 | ignore a second click right after one fires |
| `scroll_rate` | 9.0 | notches per second at full fist deflection |
| `scroll_full_deflection` | 0.12 | wrist offset from neutral that reaches full speed |
| `scroll_deadband` | 0.030 | wrist offset ignored around neutral |
| `scroll_momentum` | 0.86 | wheel inertia after the fist opens |
| `relative_gain` | 2.2 | relative-mode sensitivity |

The presets (`precise`, `balanced`, `fast`) are just bundles of these numbers.

## Verify it

No camera needed for either of these.

```bash
python scripts/test.py          # 97 unit + pipeline tests, stdlib only
python scripts/simulate.py --json docs/simulation.json --svg docs/simulation-path.svg
```

The simulator runs the *production* pipeline over a scripted hand with camera-like noise
(circle → 3 clicks → right click → drag → fist scroll) and reports measured numbers:

```json
{
  "frames": 334,
  "duration_s": 5.57,
  "moves": 232,
  "left_clicks": 4,
  "held_buttons": 0,
  "right_clicks": 1,
  "scroll_notches": 7,
  "raw_jitter_px": 17.782,
  "cursor_jitter_px": 12.295,
  "jitter_reduction_pct": 30.9,
  "max_frame_jump_px": 160.1,
  "path_length_px": 4731.0
}
```

- 3 deliberate clicks + one deliberately long pinch → **4** left clicks and **0** held
  buttons: a pinch can never become a drag.
- 1 middle pinch → exactly **1** right click.
- 1 fist held high for half a second → **7** scroll notches, no clicks.
- Jitter (mean absolute second difference of the cursor path) drops **30.9%**. The default preset
  deliberately trades smoothing for response; preset `1` restores the smoother curve.
- Largest single-frame pointer step: 160.1px - the fastest scripted phase transition, not a
  filter artefact. `docs/simulation-path.svg` plots raw vs filtered.

The test that matters most is the one that caught the real bug:

```
test_cursor_is_smoother_than_the_raw_mapping ... ok
test_fist_enters_scroll_and_suppresses_clicks ... ok
test_hand_loss_never_leaves_the_button_down   ... ok
```

97 tests in total; `scripts/test.py` exits non-zero on the first failure.

## Layout

```
virtual_mouse/
  config.py     every tunable constant
  cameras.py    which camera comes next (pure, testable)
  capture.py    grabber thread + latest-frame buffer
  filters.py    One-Euro, Schmitt trigger, deadband, sub-pixel accumulator
  gestures.py   landmark → gesture state machine
  mapping.py    absolute / relative mapping, edge curve, clamping
  actions.py    pyautogui backend + a recording backend for tests
  pipeline.py   the exact chain the app runs
  tracking.py   camera + MediaPipe, including live camera switching
  hud.py        on-camera overlay
  app.py        loop, CLI, hotkeys
scripts/        run.py · test.py · simulate.py
tests/          97 tests, no hardware required
docs/           simulation.json (add --svg to generate the path plot)
```

## Limits

- One hand, palm-facing the camera; MediaPipe needs decent light. Backlit rooms fail.
- Absolute mode cannot reach a corner if your arm cannot, that is why relative mode exists.
- 60fps tracking needs a 720p webcam; the lite model (`model_complexity=0`) is the default.
- Windows/macOS/Linux all work through `pyautogui`; Wayland needs XWayland.
- `pyautogui.FAILSAFE` is on: slam the pointer into a screen corner to abort.

## Rollback

The runtime is stateless. To revert a bad change:

```bash
git revert <commit>          # or: git checkout <tag> -- .
```

If a pointer gets stuck, press `q` (the app releases the button on exit) or hit the
failsafe corner. `--dry-run` proves the pipeline without touching the OS at all.

## License

MIT © 2026 Behrad
