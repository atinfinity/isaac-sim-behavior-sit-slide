# SPDX-License-Identifier: Apache-2.0
"""Summary sheet of the std_chair_settle run (one PNG).
    python3 diag_plot_chair.py data/std_chair_settle media/summary.png        (matplotlib, no Isaac Sim)
The frame numbers of A and B below are those of std_chair_settle.
"""
import csv, sys, math
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, FancyArrowPatch
D = sys.argv[1]
r = list(csv.DictReader(open(f"{D}/frames.csv")))
ft = list(csv.DictReader(open(f"{D}/feet.csv")))
g = lambda k, i: float(r[i][k])
gf = lambda k, i: float(ft[i][k])
f = lambda k, a, b: [float(x[k]) for x in r[a:b]]
ff = lambda k, a, b: [float(x[k]) for x in ft[a:b]]
MOVED, SIT, A0, A1, B0, B1, N = 204, 264, 265, 278, 384, 422, len(r)
step = [0.0] + [1000 * math.dist((g("root_x", i), g("root_y", i)), (g("root_x", i - 1), g("root_y", i - 1))) for i in range(1, N)]
C_WALK, C_SIT, C_A, C_B, C_L, C_R = "#9aa0a6", "#3b6fb6", "#e07b00", "#c0262d", "#7b3fa0", "#2a9d8f"
CH = dict(x0=-0.34, x1=0.26, y0=-0.30, y1=0.30)

fig = plt.figure(figsize=(13, 8.6))
gs = fig.add_gridspec(2, 3, width_ratios=[1, 1.35, 1.1], height_ratios=[1, 1.05], wspace=0.32, hspace=0.42)
fig.suptitle("omni.anim.behavior.core sit on SM_Chair.usd: feet glide on the floor while backing up (A); "
             "the seated body slides 0.26 m back (B)", fontsize=12.5, x=0.02, ha="left")


def chair(ax):
    ax.add_patch(Rectangle((CH["x0"], CH["y0"]), CH["x1"] - CH["x0"], CH["y1"] - CH["y0"], fc="#e6dfd2", ec="#6b5d45", zorder=0))
    ax.add_patch(Rectangle((CH["x0"], CH["y0"]), 0.08, CH["y1"] - CH["y0"], fc="#b9ab90", ec="none", zorder=0))


# (1) setup
ax = fig.add_subplot(gs[0, 0]); chair(ax)
ax.text(-0.9, -0.85, "chair bbox, faces +X (backrest at -X)", ha="center", fontsize=8)
ax.annotate("", xy=(0.7, 0), xytext=(0.28, 0), arrowprops=dict(arrowstyle="->", color="#6b5d45"))
ax.plot(f("root_x", 0, SIT + 1), f("root_y", 0, SIT + 1), color=C_WALK, lw=2, label="move_to, then stand 1 s")
ax.plot(f("root_x", SIT, N), f("root_y", SIT, N), color=C_SIT, lw=2, label="after sit")
ax.plot(-3, 1.5, "o", color="k"); ax.text(-3, 1.65, "start (-3, 1.5)", fontsize=8, ha="center")
ax.plot(0.6, 0, "x", color="k", ms=8); ax.text(1.15, 0.45, "move_to\n(0.6, 0)", fontsize=8, ha="center")
ax.set_xlim(-3.4, 1.7); ax.set_ylim(-1.1, 2.0); ax.set_aspect("equal")
ax.set_title("1. Setup (top view)", fontsize=10, loc="left")
ax.set_xlabel("x [m]"); ax.set_ylabel("y [m]"); ax.legend(fontsize=8, loc="upper right"); ax.grid(alpha=.3)

# (2) zoom near chair, equal scale
ax = fig.add_subplot(gs[0, 1:]); chair(ax)
ax.text(-0.15, -0.27, "chair", fontsize=8, ha="center")
ax.plot(f("root_x", SIT, N), f("root_y", SIT, N), color=C_SIT, lw=1.3, marker=".", ms=2.5, label="root after sit")
ax.plot(f("root_x", A0 - 1, A1 + 1), f("root_y", A0 - 1, A1 + 1), color=C_A, lw=5, solid_capstyle="round", alpha=.85,
        label="A: root, sit +1..+14 (0.16 m)")
ax.plot(ff("LeftFoot_x", A0 - 1, A1 + 1), ff("LeftFoot_y", A0 - 1, A1 + 1), color=C_L, lw=2, marker=".", ms=4,
        label="A: left ankle (0.19 m, height stays 0.079 m)")
ax.plot(ff("RightFoot_x", A0 - 1, A1 + 1), ff("RightFoot_y", A0 - 1, A1 + 1), color=C_R, lw=2, marker=".", ms=4,
        label="A: right ankle (0.15 m, height stays 0.079 m)")
ax.plot(f("root_x", B0, B1 + 1), f("root_y", B0, B1 + 1), color=C_B, lw=5, solid_capstyle="round", alpha=.85,
        label="B: root, frames 384–422 (0.26 m, hips 0.53 → 0.43 m)")
ax.add_patch(FancyArrowPatch((g("root_x", B0), 0.06), (g("root_x", B1), 0.06), arrowstyle="-|>", mutation_scale=14, color=C_B, lw=1.5))
ax.text(0.13, 0.075, "B: 0.8 → 29 mm/frame in one frame", fontsize=8, color=C_B, ha="center")
ax.annotate("sit issued (264),\nagent standing still", (g("root_x", SIT), g("root_y", SIT)), xytext=(0.8, -0.24), fontsize=8,
            arrowprops=dict(arrowstyle="-", color="gray"))
ax.annotate("hips lowered to 0.53 m here,\n0.26 m in front of Sit_Hips (384)", (g("root_x", B0), g("root_y", B0)), xytext=(-0.33, 0.2),
            fontsize=8, arrowprops=dict(arrowstyle="-", color="gray"))
ax.plot(0, 0, "+", color="k", ms=10); ax.text(-0.02, -0.06, "Sit_Hips\n(0, 0, 0.43)", fontsize=7, ha="right")
ax.set_xlim(-0.4, 1.3); ax.set_ylim(-0.32, 0.46); ax.set_aspect("equal")
ax.set_title("2. Near the chair (equal scale): root and ankle joints", fontsize=10, loc="left")
ax.set_xlabel("x [m] (seat forward)"); ax.set_ylabel("y [m]"); ax.grid(alpha=.3)
ax.legend(fontsize=7.5, loc="upper right", framealpha=.95)

# (3) timeline
sub = gs[1, 0:2].subgridspec(2, 1, hspace=0.12, height_ratios=[1, 1])
fr = list(range(240, 450))
a = fig.add_subplot(sub[0])
a.plot(fr, [step[i] for i in fr], color=C_SIT, lw=1.6)
a.axvspan(A0, A1, color=C_A, alpha=.3); a.text(A0 + 1, 31, "A", fontsize=9, color=C_A)
a.axvspan(B0, B1, color=C_B, alpha=.15); a.text(B0 + 2, 31, "B", fontsize=9, color=C_B)
a.annotate("384→385: 0.8 → 29 mm", (B0 + 1, step[B0 + 1]), xytext=(400, 22), fontsize=8, color=C_B, arrowprops=dict(arrowstyle="-", color=C_B))
a.axvline(SIT, color="k", ls="--", lw=1); a.text(SIT - 2, 31, "sit 264", fontsize=8, ha="right")
a.set_ylabel("root step\n[mm/frame]"); a.set_xlim(240, 450); a.set_ylim(0, 35); a.grid(alpha=.3); a.tick_params(labelbottom=False)
a.set_title("3. Over time (60 fps)", fontsize=10, loc="left")
b = fig.add_subplot(sub[1], sharex=a)
b.plot(fr, [g("hips_h", i) for i in fr], color="#555", lw=1.6, label="Hips joint")
b.plot(fr, [gf("LeftFoot_h", i) for i in fr], color=C_L, lw=1.3, label="left ankle")
b.plot(fr, [gf("RightFoot_h", i) for i in fr], color=C_R, lw=1.3, ls="--", label="right ankle")
b.axvspan(A0, A1, color=C_A, alpha=.3); b.axvspan(B0, B1, color=C_B, alpha=.15)
b.axvline(SIT, color="k", ls="--", lw=1)
b.axhline(0.43, color="#555", lw=.6, ls=":"); b.text(444, 0.45, "Sit_Hips 0.43", fontsize=7, ha="right")
b.set_ylabel("height [m]"); b.set_xlabel("frame"); b.set_ylim(-0.05, 1.05); b.grid(alpha=.3)
b.legend(fontsize=7.5, loc="center left", ncol=3, bbox_to_anchor=(0.0, 0.62))

# (4) findings
ax = fig.add_subplot(gs[1, 2]); ax.axis("off")
ax.set_title("4. What the variations show", fontsize=10, loc="left")
txt = (
 "Chair, 6 runs (3 start points, with and\n"
 "without the 1 s wait before sit):\n"
 "- A: the feet slide 0.21–0.54 m on the floor\n"
 "  over sit +1..+40 in every run\n"
 "- B: same in every run: at hips 0.526 m,\n"
 "  root 0.26 m in front of Sit_Hips\n"
 "- without the wait, move_to returns while\n"
 "  still walking at 0.8 m/s; that adds\n"
 "  sideways speed to A, but A stays\n"
 "  when the agent stands still\n"
 "- deterministic: same args, same numbers\n"
 "\n"
 "Isaac Sim 6.2.0 (behavior.core 110.4.0):\n"
 "  std_chair run: same path as 6.1.0\n  (root ≤ 0.05 mm)\n"
 "\n"
 "Solid 0.5 m box seat: the feet also step\n"
 "  onto the box top (box only)"
)
ax.text(0, 1, txt, va="top", fontsize=8.5, linespacing=1.38)
fig.text(0.02, -0.015, "Isaac Sim 6.1.0 / omni.anim.behavior.core 110.3.5 / measured values of the std_chair_settle run "
         "(--settle 1: sit is issued after the agent has stood still for 1 s)", fontsize=8, color="gray")
fig.savefig(sys.argv[2], dpi=130, bbox_inches="tight")
