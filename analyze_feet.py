# SPDX-License-Identifier: Apache-2.0
"""Foot sliding while a foot is on the floor, from <out>/feet.csv (repro_sit_slide.py --feet).
    python3 analyze_feet.py out/default_feet [--json]          (plain Python 3, no Isaac Sim)
A foot joint is "on the floor" in a frame when its height is within CONTACT of the lowest height that joint
reaches while the agent walks to the seat (frames before `sit`, root height 0). The lowest height of the whole run
is not used: once seated, the whole body sinks about 7 cm (root height down to -0.07 m), toes below the floor. For each joint, and for each frame window below, it prints:
  - the horizontal step of the joint in every frame where it is on the floor in both that frame and the one before
  - the sum of those steps over each run of consecutive on-floor frames, and the largest speed
Windows: sit +1..+14 (A: the agent backs up to the seat), each range of sideways root motion after `sit` that repro_sit_slide.py reports in summary.json
(root_sit_slide_ranges; A1 = +22..+25 and A2 = +48..+60 in the default run), sit +9..+69 (frames 200-260 of the
default run), and the seated snap (the frame with the largest one-frame lateral root step once the Hips joint is
below 0.6 m, and the one before it).
"""
import csv
import json
import math
import sys
from pathlib import Path

CONTACT = 0.02  # [m] above the joint's lowest height in the run


def load(d: Path):
    feet = list(csv.DictReader(open(d / "feet.csv")))
    frames = list(csv.DictReader(open(d / "frames.csv")))
    s = json.loads((d / "summary.json").read_text())
    joints = sorted({k[:-2] for k in feet[0] if k.endswith("_x")})
    return feet, frames, s, joints


def window(feet, joint, a, b, fps, low):
    """Steps of `joint` between consecutive on-floor frames, for frame pairs (i-1, i) with a <= i <= b."""
    on = lambda r: float(r[f"{joint}_h"]) <= low + CONTACT  # noqa: E731
    steps, runs, cur = [], [], None
    for i in range(max(a, 1), min(b, len(feet) - 1) + 1):
        r0, r1 = feet[i - 1], feet[i]
        if on(r0) and on(r1):
            st = math.hypot(float(r1[f"{joint}_x"]) - float(r0[f"{joint}_x"]),
                            float(r1[f"{joint}_y"]) - float(r0[f"{joint}_y"]))
            steps.append((i, st))
            if cur and cur["end"] == i - 1:
                cur["end"], cur["sum_m"] = i, cur["sum_m"] + st
            else:
                cur = {"start": i - 1, "end": i, "sum_m": st}
                runs.append(cur)
        else:
            cur = None
    on_frames = sum(1 for i in range(a, b + 1) if 0 <= i < len(feet) and on(feet[i]))
    total = math.hypot(float(feet[b][f"{joint}_x"]) - float(feet[a - 1][f"{joint}_x"]),
                       float(feet[b][f"{joint}_y"]) - float(feet[a - 1][f"{joint}_y"]))
    return {"frames": [a, b], "net_move_any_height_m": round(total, 4), "on_floor_frames": on_frames, "of": b - a + 1,
            "max_step_m": round(max((x for _, x in steps), default=0.0), 4),
            "max_speed_m_s": round(max((x for _, x in steps), default=0.0) * fps, 3),
            "sum_m": round(sum(x for _, x in steps), 4),
            "runs": [{**r, "sum_m": round(r["sum_m"], 4)} for r in runs],
            "steps": [(i, round(x, 4)) for i, x in steps]}


def main():
    d = Path(sys.argv[1])
    feet, frames, s, joints = load(d)
    fps, si = s["fps"], s["sit_issued_frame"]
    seated = s.get("seated_frame") or si
    # snap: largest one-frame lateral root step (across the seat facing) once the Hips joint is low (seated pose)
    cand = [(abs(float(r["root_lat_seat_step"])), int(r["frame"])) for r in frames[si:]
            if float(r["hips_h"]) < 0.6]
    snap = max(cand)[1] if cand else None
    wins = {f"A{k + 1}": (r["start"], r["end"]) for k, r in enumerate(s.get("root_sit_slide_ranges", []))}
    wins["sit+1..14"] = (si + 1, si + 14)
    wins["sit+9..69"] = (si + 9, si + 69)
    if snap is not None:
        wins["snap"] = (snap, snap)
    res = {"sit_issued_frame": si, "snap_frame": snap, "contact_m": CONTACT, "joints": {}}
    ref = (0, si - 1)
    res["reference_frames"] = list(ref)
    for j in joints:
        low = min(float(feet[i][f"{j}_h"]) for i in range(ref[0], ref[1] + 1))
        res["joints"][j] = {"lowest_h_m": round(low, 4),
                            **{k: window(feet, j, a, b, fps, low) for k, (a, b) in wins.items()}}
        if snap is not None:
            r0, r1 = feet[snap - 1], feet[snap]
            res["joints"][j]["snap_step_any_contact_m"] = round(math.hypot(
                float(r1[f"{j}_x"]) - float(r0[f"{j}_x"]), float(r1[f"{j}_y"]) - float(r0[f"{j}_y"])), 4)
            res["joints"][j]["snap_h_m"] = [round(float(r0[f"{j}_h"]), 4), round(float(r1[f"{j}_h"]), 4)]
    if "--json" in sys.argv:
        print(json.dumps(res, indent=1))
        return
    print(f"{d}: sit at {si}, snap {snap - 1 if snap else None}->{snap}, on floor = within {CONTACT} m of lowest "
          f"in frames {ref[0]}-{ref[1]}")
    xy = lambda i: (float(frames[i]["root_x"]), float(frames[i]["root_y"]))  # noqa: E731
    a, b = si, si + 14
    print(f"  root sit+1..14 [{a + 1}, {b}]: net move {math.dist(xy(a), xy(b)):.4f} m, "
          f"sum of steps {sum(math.dist(xy(i - 1), xy(i)) for i in range(a + 1, b + 1)):.4f} m")
    if snap is not None:
        print(f"  root snap {snap - 1}->{snap}: step {math.dist(xy(snap - 1), xy(snap)):.4f} m "
              f"(frame before: {math.dist(xy(snap - 2), xy(snap - 1)):.4f} m)")
    for j, r in res["joints"].items():
        print(f"  {j} (lowest {r['lowest_h_m']} m)")
        for k in wins:
            w = r[k]
            runs = "; ".join(f"{x['start']}-{x['end']}: {x['sum_m']}" for x in w["runs"]) or "-"
            print(f"    {k:9s} {w['frames']}: on floor {w['on_floor_frames']}/{w['of']}, sum {w['sum_m']} m, "
                  f"max step {w['max_step_m']} m ({w['max_speed_m_s']} m/s); runs {runs}; "
                  f"net move {w['frames'][0] - 1}->{w['frames'][1]} at any height {w['net_move_any_height_m']} m")
        if snap is not None:
            print(f"    snap step {r['snap_step_any_contact_m']} m, height {r['snap_h_m']}")


if __name__ == "__main__":
    main()
