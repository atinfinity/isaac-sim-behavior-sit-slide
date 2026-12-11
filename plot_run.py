# SPDX-License-Identifier: Apache-2.0
"""Plot one run of repro_sit_slide.py: top view of the root track (sit section) and, per frame, the lateral speed
across the body facing and the body yaw. Frames over the threshold are red.
    python plot_run.py out/default            -> out/default/plot.png
"""
import csv
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

d = Path(sys.argv[1])
rows = list(csv.DictReader(open(d / "frames.csv")))
s = json.loads((d / "summary.json").read_text())
k0 = s["sit_issued_frame"] or 0
seg = rows[max(0, k0 - 30):]
f = [int(r["frame"]) for r in seg]
x = [float(r["root_x"]) for r in seg]
y = [float(r["root_y"]) for r in seg]
v = [float(r["root_lat_speed_body"]) for r in seg]
yaw = [float(r["yaw_facing_deg"]) for r in seg]
hot = [i for i, r in enumerate(seg) if int(r["frame"]) >= k0 and v[i] > 0.25]

fig, ax = plt.subplots(1, 3, figsize=(16, 5))
ax[0].plot(x, y, "-", color="0.6", lw=1)
ax[0].scatter(x, y, c=f, s=6, cmap="viridis")
ax[0].scatter([x[i] for i in hot], [y[i] for i in hot], s=18, color="red", label="lateral speed > 0.25 m/s")
ax[0].plot([s["sit_hips_world_m"][0]], [s["sit_hips_world_m"][1]], "kx", ms=10, label="Sit_Hips effector")
ax[0].set_aspect("equal")
ax[0].set_title("root (x, y) from 30 frames before sit [m]")
ax[0].legend(fontsize=8)
ax[1].plot(f, v, "-", lw=1)
ax[1].axhline(0.25, color="red", ls="--", lw=1)
ax[1].axvline(k0, color="k", ls=":", lw=1, label="sit issued")
if s.get("seated_frame") is not None:
    ax[1].axvline(s["seated_frame"], color="g", ls=":", lw=1, label="at seat, still 0.5 s")
ax[1].set_title("lateral speed across body facing (0.2 s avg) [m/s]")
ax[1].set_xlabel("frame")
ax[1].legend(fontsize=8)
ax[2].plot(f, yaw, "-", lw=1)
ax[2].axvline(k0, color="k", ls=":", lw=1)
ax[2].set_title("body yaw (get_facing_direction) [deg]")
ax[2].set_xlabel("frame")
fig.tight_layout()
fig.savefig(d / "plot.png", dpi=90)
print(d / "plot.png")
