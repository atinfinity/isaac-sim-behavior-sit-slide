# isaac-sim-behavior-sit-slide

Minimal, standalone repro for two problems with `sit` in Isaac Sim's `omni.anim.behavior.core`, on Isaac Sim's own
office chair (`/Isaac/Environments/Office/Props/SM_Chair.usd`):

- **A. The feet slide on the floor while the agent backs up to the chair.** In `sit` +1..+14 the root moves 0.16 m
  back toward the chair (12-14 mm per frame, 0.73-0.82 m/s). Both ankle joints stay at 0.079 m, their lowest height
  while walking, so the feet are not lifted, yet they move 0.19 m (left) and 0.15 m (right), up to 22 mm per frame
  (1.3 m/s). This happens even when the agent has stood still for 1 s before `sit` is issued.
- **B. The seated body slides 0.26 m back in one go.** Once the hips joint is down at 0.526 m, the root is still
  0.26 m in front of the `Sit_Hips` effector. In one frame (384 -> 385) the root goes from 0.8 mm to 29 mm per frame
  (1.8 m/s), then slides back onto the effector over about 37 frames while the hips go down to 0.431 m. The seated
  feet move with it (2.7 and 3.0 cm in the first frame).

Both are deterministic: runs with the same arguments give the same numbers. The numbers above are from the
`std_chair_settle` run (`sit` issued at frame 264, 60 fps).

![Summary sheet of std_chair_settle](media/summary.png)

Videos (knee-high camera on the feet, `std_chair_settle`, 20 fps = one third of real time; foot joints marked on
the floor below them with a 12-frame trail, filled = on the floor):

- [A: frames 250-320](media/chair_settle_feet_frames250-320_20fps.mp4) (`sit` at 264)
- [B: frames 370-430](media/chair_settle_feet_frames370-430_20fps.mp4) (B starts at 384 -> 385)

Key frames of `std_chair_settle`, top row A (258, 264 = `sit`, 268, 272, 278), bottom row B (384, 385, 390, 400, 422):

![Key frames of std_chair_settle](media/chair_settle_feet_keyframes.png)

Key frames of `std_chair` (no wait; `sit` at 204): 198, 204, 207, 210, 214 and 217, 222, 230, 245, 260:

![Key frames of std_chair](media/chair_feet_keyframes.png)

Per-frame plot of `std_chair_settle` (top view of the root, sideways speed, body yaw):

![Plot of std_chair_settle](media/plot_chair_settle.png)

## What the repro does

`repro_sit_slide.py` builds a new stage in code (Z-up, metres, 60 fps, fixed time stepping): a 10 m x 10 m floor,
`SM_Chair.usd` with its bounding-box centre at the origin (facing +X) with `BehaviorPropAPI`, a `Behavior/Sit`
effector and a `Behavior/Sit_Hips` effector 0.43 m high (the layout of `CubeWithEffector` in the extension's
`data/tests/usd/sit/sit.usda`), and a baked NavMeshVolume. It adds one agent from the public Behavior sample assets
(the character and motion library used by `omni.anim.behavior.core`'s own sit test) at (-3, 1.5), calls
`agent.move_to((0.6, 0, 0))`, waits `--settle` seconds after it succeeds, then calls `agent.sit("/World/Seat")`.
Every frame it records the root (`get_world_translation`, `get_facing_direction`, `get_world_rotation`) and the
world position of the `Hips` joint, and with `--feet` the `LeftFoot`, `RightFoot`, `LeftToeBase` and `RightToeBase`
joints. Run `python repro_sit_slide.py --help` for all options.

## Requirements

- Isaac Sim 6.1.0 (`pip install isaacsim==6.1.0.0`) or 6.2.0 (`pip install "isaacsim[all,extscache]==6.2.0.0"`),
  Python 3.12. Both give the same results. Tested with `omni.anim.behavior.core` 110.3.5 (6.1.0) and 110.4.0 (6.2.0).
- Network access: the chair and the character are loaded from the public Isaac Sim / Behavior asset servers.
- Tested on NVIDIA GeForce RTX 2080 Ti (11 GB), driver 595.99.02 (CUDA 13.2), Ubuntu 24.04, headless.
- Analysis: `analyze.py` and `analyze_feet.py` need only Python 3. `plot_run.py` and `diag_plot_chair.py` need
  matplotlib, `feet_media.py` needs Pillow and `ffmpeg` on `PATH`. matplotlib and Pillow are in the Isaac Sim pip
  environment.

## Reproduce

`python` is the Python of the Isaac Sim pip environment. Each run takes a few minutes and writes to `out/<run>/`.

```bash
CHAIR="--feet --seat-asset /Isaac/Environments/Office/Props/SM_Chair.usd --hips-height 0.43"
# wait 1 s after move_to succeeds, so the agent stands still when sit is issued
OMNI_KIT_ACCEPT_EULA=YES python repro_sit_slide.py --out out/std_chair_settle $CHAIR --settle 1
python3 analyze.py out/std_chair_settle
python3 analyze_feet.py out/std_chair_settle
```

`analyze_feet.py` prints `sit at 264, snap 384->385`, then the root net move over `sit` +1..+14 (A, 0.1553 m) and
the root step at 384 -> 385 (B, 0.0294 m, after 0.0008 m), and per foot joint the move while on the floor in each
window (`sit+1..14`: `LeftFoot` 0.1947 m, `RightFoot` 0.1534 m, both on the floor 14/14 frames).
`analyze.py` prints the sideways root motion after `sit` as JSON. The same commands work on the recorded runs in
`data/`, e.g. `python3 analyze_feet.py data/std_chair_settle`.

Plots and media:

```bash
python plot_run.py out/std_chair_settle                                   # -> out/std_chair_settle/plot.png
python diag_plot_chair.py out/std_chair_settle out/summary.png            # summary sheet
# knee-high camera on the feet, PNGs of frames 250-320 and 370-430, then the foot joints marked on them
OMNI_KIT_ACCEPT_EULA=YES python repro_sit_slide.py --out out/std_chair_settle_rec $CHAIR --settle 1 \
    --camera feet --record 250:320,370:430
python feet_media.py out/std_chair_settle_rec 250:320 370:430 --fps 20 \
    --keys 258,264,268,272,278 --keys 384,385,390,400,422
```

All variations: `PY=python ./run_matrix.sh` (one Isaac Sim process per run, logs in `out/<run>.log`).

The viewport capture lags the simulation by 2 frames; `repro_sit_slide.py` saves each PNG under the data frame it
shows (`--capture-lag 2`), so all media are numbered by data frame.

## Variations (`run_matrix.sh`)

All use the chair. `_settle` = `--settle 1`. "Sideways" is a 0.2 s centred moving average of the root velocity
across the body facing; the ranges are where it is above 0.25 m/s after `sit`. A foot joint is on the floor when it
is within 2 cm of its lowest height while walking to the seat.

| run | start | root speed in the 5 frames before `sit` | sideways > 0.25 m/s after `sit` (frames after `sit`, m, max m/s) | feet over `sit` +1..+40: frames on the floor, move on the floor, max speed (left; right) | B: jump at, then slide |
|---|---|---|---|---|---|
| std_chair | (-3, 1.5) | up to 0.8 m/s (still walking) | 0-5 (-0.062, 0.56) | 40/40, 0.54 m, 1.9 m/s; 32/40, 0.22 m, 1.7 m/s | +121: 0.030 m, then 0.26 m |
| std_chair_settle | (-3, 1.5) | 0.01 m/s | 0-6 (-0.055, 0.32) | 40/40, 0.38 m, 1.6 m/s; 40/40, 0.33 m, 1.7 m/s | +121: 0.029 m, then 0.26 m |
| std_chair_front | (3, 0) | up to 0.8 m/s | 28-29 (-0.005, 0.25) | 27/40, 0.24 m, 1.1 m/s; 23/40, 0.21 m, 1.3 m/s | +149: 0.029 m, then 0.26 m |
| std_chair_front_settle | (3, 0) | 0.01 m/s | none | 31/40, 0.23 m, 1.0 m/s; 27/40, 0.25 m, 1.5 m/s | +149: 0.029 m, then 0.26 m |
| std_chair_side | (0.6, 3) | up to 0.8 m/s | none | 34/40, 0.34 m, 1.3 m/s; 37/40, 0.35 m, 0.9 m/s | +140: 0.029 m, then 0.26 m |
| std_chair_side_settle | (0.6, 3) | 0.01 m/s | 15-17 (-0.004, 0.26) | 40/40, 0.34 m, 1.1 m/s; 38/40, 0.35 m, 0.9 m/s | +140: 0.029 m, then 0.26 m |

Without `--settle`, `move_to` reports success while the agent is still walking at 0.8 m/s; issuing `sit` right away
adds that leftover walk to the start of A. Waiting 1 s removes it, but the feet still slide, so A comes from `sit`
itself. B is the same in every run. On 6.2.0, `std_chair` matches 6.1.0 to within 0.05 mm per frame.

## Box-shaped seat

Without `--seat-asset`, the script uses a 0.5 x 0.5 x 0.45 m box at the origin (`Sit_Hips` 0.45 m high) instead of
the chair (`python repro_sit_slide.py --out out/default --feet`; recorded in `data/box_default`). It is worse: the
body yaw swings from -24 to -119 deg and back while turning to sit, the feet slide 0.13-0.19 m on the floor in
`sit` +48..+60, each foot rises 0.29 m in one frame onto the box top, and B happens too (at 362 -> 363, mostly
sideways, +0.030 m across the seat facing).

## Files

| file | what it is |
|---|---|
| `repro_sit_slide.py` | the repro (Isaac Sim). Writes `frames.csv`, `feet.csv` (`--feet`), `summary.json` and, with `--record`, viewport PNGs |
| `analyze.py` | sideways root motion after `sit`, from `frames.csv` (plain Python 3) |
| `analyze_feet.py` | A and B root numbers and foot sliding while on the floor, from `feet.csv` (plain Python 3) |
| `plot_run.py` | top view of the root, sideways speed and yaw per frame (matplotlib) |
| `diag_plot_chair.py` | the summary sheet `media/summary.png` (matplotlib) |
| `feet_media.py` | marks the foot joints on the viewport PNGs, makes the mp4s and key-frame sheets (Pillow, ffmpeg) |
| `run_matrix.sh` | runs all variations (chair, then box) |
| `data/std_chair_settle/` | chair, `--settle 1` (the main case): `frames.csv`, `feet.csv`, `summary.json` |
| `data/std_chair/` | chair, no wait before `sit` |
| `data/box_default/` | box-shaped seat, default arguments with `--feet` |
| `media/summary.png` | summary sheet of `std_chair_settle` |
| `media/chair_settle_feet_frames250-320_20fps.mp4`, `media/chair_settle_feet_frames370-430_20fps.mp4` | feet videos of A and B |
| `media/chair_settle_feet_keyframes.png`, `media/chair_feet_keyframes.png` | key frames of `std_chair_settle` and `std_chair` |
| `media/plot_chair_settle.png` | `plot_run.py` output of `std_chair_settle` |

`frames.csv` has one row per frame: root and `Hips` joint world position [m], body yaw, lateral steps and speeds.
`feet.csv` has the world position [m] of the four foot joints per frame. `summary.json` has the run status, the
frame where `sit` was issued, extension versions and the slide ranges.

## License

Apache-2.0, see [LICENSE](LICENSE).
