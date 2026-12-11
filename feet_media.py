# SPDX-License-Identifier: Apache-2.0
"""Mark the feet on the viewport PNGs of a `repro_sit_slide.py --feet --record ... --camera feet` run.
    python3 feet_media.py out/default_feet_rec 200:260 268:283 355:364 --lag 2 --keys 212,216,238,244,251 ...
(plain Python 3 + Pillow, and ffmpeg for the mp4.) Ranges and key frames are data frames (frames.csv / feet.csv).
--lag N: the viewport PNG file k shows the pose of data frame k - N. repro_sit_slide.py now saves each capture under
the data frame it shows (--capture-lag 2), so use --lag 0 (the default) for new recordings. Recordings made before
that fix need --lag 2. Data frame k is drawn on PNG k + N and saved as marked/k.png.
For each joint in feet.csv, the point straight below it on the floor is projected onto the image with
camera.json. Each marked frame shows the floor trail of the last 12 frames: a filled dot where the joint is on the
floor (within 2 cm of its lowest height in the run, as analyze_feet.py), a ring where it is lifted.
Output: <out>/marked/NNNNN.png, <out>/feet_<A>-<B>.mp4 per range (60 fps; 10 fps when the range is <= 20 frames; --fps N to set it),
and <out>/feet_keyframes.png (one row per --keys list, cropped to the feet).
"""
import csv
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

CONTACT, TRAIL = 0.02, 12
COL = {"Left": (40, 120, 255), "Right": (255, 70, 40)}
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def projector(cam):
    m = cam["cam_to_world_rows"]  # row-vector convention: p_world = p_cam * M
    r = [row[:3] for row in m[:3]]
    t = m[3][:3]
    w, h, f, ha = cam["width"], cam["height"], cam["focal_length"], cam["horizontal_aperture"]
    s = w / ha  # pixels per aperture unit (horizontal fit)

    def proj(x, y, z):
        d = (x - t[0], y - t[1], z - t[2])
        xc, yc, zc = (sum(d[k] * r[i][k] for k in range(3)) for i in range(3))  # p_cam = d * R^T
        if zc >= 0:
            return None
        return w / 2 + f * xc / -zc * s, h / 2 - f * yc / -zc * s
    return proj


def main():
    d = Path(sys.argv[1])
    spans = [tuple(int(v) for v in a.split(":")) for a in sys.argv[2:] if ":" in a]
    keys = [[int(v) for v in sys.argv[i + 1].split(",")] for i, a in enumerate(sys.argv) if a == "--keys"]
    lag = next((int(sys.argv[i + 1]) for i, a in enumerate(sys.argv) if a == "--lag"), 0)
    fps = next((int(sys.argv[i + 1]) for i, a in enumerate(sys.argv) if a == "--fps"), 0)
    cam = json.loads((d / "camera.json").read_text())
    proj = projector(cam)
    feet = {int(r["frame"]): r for r in csv.DictReader(open(d / "feet.csv"))}
    joints = sorted({k[:-2] for k in next(iter(feet.values())) if k.endswith("_x")})
    low = {j: min(float(r[f"{j}_h"]) for r in feet.values()) for j in joints}
    font = ImageFont.truetype(FONT, 22)
    small = ImageFont.truetype(FONT, 16)
    (d / "marked").mkdir(exist_ok=True)
    s = json.loads((d / "summary.json").read_text())
    si = s.get("sit_issued_frame") or 0
    for a, b in spans:
        for n in range(a, b + 1):
            src = d / "png" / f"{n + lag:05d}.png"
            if not src.exists():
                continue
            im = Image.open(src).convert("RGB")
            dr = ImageDraw.Draw(im)
            for j in joints:
                col = COL["Left" if j.startswith("Left") else "Right"]
                toe = "Toe" in j
                pts = []
                for k in range(max(a, n - TRAIL), n + 1):
                    r = feet.get(k)
                    if r is None:
                        continue
                    p = proj(float(r[f"{j}_x"]), float(r[f"{j}_y"]), 0.0)
                    if p:
                        pts.append((p, float(r[f"{j}_h"]) <= low[j] + CONTACT, k == n))
                if len(pts) > 1:
                    dr.line([p for p, _, _ in pts], fill=col, width=2)
                for p, on, cur in pts:
                    rad = (7 if cur else 3) if not toe else (5 if cur else 2)
                    box = [p[0] - rad, p[1] - rad, p[0] + rad, p[1] + rad]
                    if toe:
                        dr.rectangle(box, fill=col if on else None, outline=col, width=2)
                    else:
                        dr.ellipse(box, fill=col if on else None, outline=col, width=2)
            dr.rectangle([0, 0, 1280, 34], fill=(0, 0, 0))
            dr.text((10, 5), f"frame {n} (sit {n - si:+d})", fill=(255, 255, 255), font=font)
            dr.text((330, 8), "floor projection of foot joints, last 12 frames: blue = left, red = right, "
                    "circle = Foot, square = ToeBase, filled = on the floor", fill=(220, 220, 220), font=small)
            im.save(d / "marked" / f"{n:05d}.png")
        rate = fps or (10 if b - a <= 20 else 60)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(rate), "-start_number", str(a),
                        "-i", str(d / "marked" / "%05d.png"), "-frames:v", str(b - a + 1), "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", "-crf", "20", str(d / f"feet_{a}-{b}.mp4")], check=True)
    if keys:
        crop = (240, 140, 1040, 640)  # the feet
        tw, th = 400, 250
        cols = max(len(k) for k in keys)
        sheet = Image.new("RGB", (tw * cols, th * len(keys)), (255, 255, 255))
        for row, ks in enumerate(keys):
            for c, n in enumerate(ks):
                im = Image.open(d / "marked" / f"{n:05d}.png").crop(crop).resize((tw, th))
                dr = ImageDraw.Draw(im)
                dr.rectangle([0, 0, tw, 26], fill=(0, 0, 0))
                dr.text((6, 2), f"frame {n} (sit {n - si:+d})", fill=(255, 255, 255), font=font)
                sheet.paste(im, (c * tw, row * th))
        sheet.save(d / "feet_keyframes.png")


if __name__ == "__main__":
    main()
