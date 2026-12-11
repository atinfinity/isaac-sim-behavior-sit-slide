# SPDX-License-Identifier: Apache-2.0
"""Summarise the lateral motion of one or more runs of repro_sit_slide.py (reads <out>/frames.csv, summary.json).
    python analyze.py out/default [out/other ...]           (plain Python 3, no Isaac Sim)
Per run, in the sit section (from the frame `sit` was issued):
  - slide: runs of frames whose lateral speed across the body facing (0.2 s centred average) exceeds 0.25 m/s,
    with the lateral displacement over the run
  - step: single frames whose lateral step across the seat facing exceeds 1 cm (a 1 cm step in one frame at
    60 fps is 0.6 m/s); hips_h is the Hips joint height at that frame (about 0.45-0.55 m = already seated)
"""
import csv
import json
import math
import sys
from pathlib import Path

STEP = 0.01  # [m] one-frame lateral step reported as a "step"


def ranges(idx):
    out = []
    for i in idx:
        if out and i == out[-1][1] + 1:
            out[-1][1] = i
        else:
            out.append([i, i])
    return out


def analyze(d: Path) -> dict:
    rows = list(csv.DictReader(open(d / "frames.csv")))
    s = json.loads((d / "summary.json").read_text())
    k = s["sit_issued_frame"]
    if k is None:
        return {"run": d.name, "status": s["status"], "note": "sit never issued"}
    fy = math.radians(s["seat_facing_deg"])
    res = {"run": d.name, "status": s["status"], "sit_issued_frame": k, "slides": [], "steps": []}
    hot = [int(r["frame"]) for r in rows[k:] if float(r["root_lat_speed_body"]) > 0.25]
    for a, b in ranges(hot):
        bf = math.radians(float(rows[a]["yaw_facing_deg"]))
        p0, p1 = rows[max(a - 1, 0)], rows[b]
        dx, dy = float(p1["root_x"]) - float(p0["root_x"]), float(p1["root_y"]) - float(p0["root_y"])
        res["slides"].append({"frames_after_sit": [a - k, b - k], "n": b - a + 1,
                              "lateral_m": round(-dx * math.sin(bf) + dy * math.cos(bf), 4),
                              "yaw_deg": [round(float(rows[a]["yaw_facing_deg"]), 1),
                                          round(float(rows[b]["yaw_facing_deg"]), 1)],
                              "hips_h": round(float(rows[a]["hips_h"]), 3)})
    for r in rows[k + 1:]:
        lat = float(r["root_lat_seat_step"])
        if abs(lat) > STEP:
            res["steps"].append({"frame_after_sit": int(r["frame"]) - k, "lateral_m": round(lat, 4),
                                 "hips_h": round(float(r["hips_h"]), 3),
                                 "yaw_deg": round(float(r["yaw_facing_deg"]), 1)})
    last = rows[-1]
    hw = s["sit_hips_world_m"]
    res["final_root_offset_from_effector_m"] = round(math.hypot(float(last["root_x"]) - hw[0],
                                                                float(last["root_y"]) - hw[1]), 4)
    return res


if __name__ == "__main__":
    for a in sys.argv[1:]:
        print(json.dumps(analyze(Path(a))))
