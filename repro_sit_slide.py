# SPDX-License-Identifier: Apache-2.0
"""Minimal repro: a seated omni.anim.behavior agent slides sideways for a few frames after `sit`.

Standalone: only Isaac Sim, the omni.anim.* extensions that ship with it, and the public Behavior sample assets
(character + motion library) that omni.anim.behavior.core's own tests use. A new stage is built in code:
a floor, one box-shaped seat (like the `CubeWithEffector` prop of omni.anim.behavior.core's sit test), a
NavMeshVolume, and one agent. The agent walks to a point in front of the seat (move_to), then `sit(seat)` is
issued. Every frame the agent root, its facing and the Hips joint are recorded in world space.

Run (Isaac Sim pip install, or ./python.sh):
    OMNI_KIT_ACCEPT_EULA=YES python repro_sit_slide.py --out out/default
Options to vary the setup are listed in --help. Output: <out>/frames.csv (one row per frame),
<out>/summary.json, and with --record A:B the viewport frames A..B as PNG (+ mp4 when ffmpeg is on PATH).
With --feet, the world position of the foot joints is also written to <out>/feet.csv (frames.csv is unchanged).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import subprocess
import sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--out", default="out/default", help="output directory")
ap.add_argument("--up", choices=("Z", "Y"), default="Z", help="stage up axis (Z: Isaac Sim default, metres). "
                "Y (centimetres) is NOT working yet: the navmesh bake fails, so the agent never moves")
ap.add_argument("--seat-yaw", type=float, default=0.0, help="[deg] direction the seated person faces (about up)")
ap.add_argument("--spawn", default="-3.0,1.5", help="[m] start point x,y (in the floor plane, seat at the origin)")
ap.add_argument("--approach", choices=("move_to", "direct"), default="move_to",
                help="move_to: walk to 0.6 m in front of the seat first, then sit; direct: sit right away")
ap.add_argument("--hips", choices=("local", "world"), default="local",
                help="Sit_Hips effector authored as a child in the seat's space (local, as the sample) or with "
                "resetXformStack in world space (world)")
ap.add_argument("--hips-height", type=float, default=0.45, help="[m] height of the Sit_Hips effector above the floor")
ap.add_argument("--hips-forward", type=float, default=0.0, help="[m] Sit_Hips offset from the seat centre along the facing")
ap.add_argument("--seat-asset", help="use this chair USD as the seat instead of the box. A path starting with "
                "/Isaac/ is taken under isaacsim.storage.native.get_assets_root_path(). The chair has to be Z-up "
                "and face +X; its bounding-box centre (x, y) is put at the origin")
ap.add_argument("--fps", type=float, default=60.0)
ap.add_argument("--seconds", type=float, default=40.0)
ap.add_argument("--settle", type=float, default=0.0,
                help="[s] after move_to succeeds, wait this long before issuing sit (0: sit right away)")
ap.add_argument("--capture-lag", type=int, default=2,
                help="[frames] the viewport image captured at frame n shows the pose of frame n - LAG (2 in this "
                "setup, found from one-frame jumps in the data). PNGs are saved under the frame number they show")
ap.add_argument("--after-sit", type=float, default=3.0, help="[s] keep recording after the agent is seated")
ap.add_argument("--record", help="A:B[,C:D...] save the viewport of frames A..B as PNG (renders at 1280x720)")
ap.add_argument("--camera", choices=("overview", "feet"), default="overview",
                help="viewport camera for --record: overview (3 m away, 1.8 m high) or feet (knee high, oblique "
                "side view of the floor in front of the seat); the camera is saved to <out>/camera.json")
ap.add_argument("--feet", action="store_true",
                help="also write <out>/feet.csv: world position [m] of the foot joints every frame")
args = ap.parse_args()

from isaacsim import SimulationApp

app = SimulationApp({"headless": True, **({"width": 1280, "height": 720} if args.record else {})})
import carb
import omni.kit.app
import omni.kit.commands
import omni.timeline
import omni.usd

em = omni.kit.app.get_app().get_extension_manager()
EXTS = ("omni.usd.metrics.assembler", "omni.usd.metrics.assembler.physics", "omni.anim.navigation.core",
        "omni.anim.graph.core", "omni.anim.behavior.core")
for e in EXTS:
    em.set_extension_enabled_immediate(e, True)
app.update()
import omni.anim.behavior.core as bh
import omni.anim.navigation.core as nav
from pxr import Gf, Sdf, Usd, UsdGeom, UsdLux, Vt

# Public sample assets used by omni.anim.behavior.core's own tests (data/tests/usd/sit/sit.usda)
ASSETS = "https://omniverse-content-staging.s3.us-west-2.amazonaws.com/Assets/Behavior/110.0/Samples/Assets"
TERM = ("SUCCEEDED", "FAILED", "INVALID", "CANCELED", "CANCELLED", "ABORTED")
out = Path(args.out)
out.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------- stage
ctx = omni.usd.get_context()
ctx.new_stage()
app.update()
stage = ctx.get_stage()
Z = args.up == "Z"
U = 1.0 if Z else 100.0  # stage units per metre
UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z if Z else UsdGeom.Tokens.y)
UsdGeom.SetStageMetersPerUnit(stage, 1.0 / U)
stage.SetTimeCodesPerSecond(args.fps)
stage.SetFramesPerSecond(args.fps)
world = UsdGeom.Xform.Define(stage, "/World")
stage.SetDefaultPrim(world.GetPrim())


def P(x: float, y: float, h: float) -> Gf.Vec3d:
    """Floor-plane (x, y) and height h in metres -> stage point."""
    return Gf.Vec3d(x * U, y * U, h * U) if Z else Gf.Vec3d(x * U, h * U, -y * U)


def floor_xy(p) -> tuple[float, float, float]:
    """Stage point -> (x, y, h) in metres (inverse of P)."""
    p = [float(v) for v in p]
    return (p[0] / U, p[1] / U, p[2] / U) if Z else (p[0] / U, -p[2] / U, p[1] / U)


def yaw_rot(deg: float) -> Gf.Vec3d:
    """rotateXYZ turning about the up axis by `deg` (the floor-plane yaw; +x = 0)."""
    return Gf.Vec3d(0, 0, deg) if Z else Gf.Vec3d(0, deg, 0)


# floor: a 10 m x 10 m quad
fl = UsdGeom.Mesh.Define(stage, "/World/Floor")
c = [P(-5, -5, 0), P(5, -5, 0), P(5, 5, 0), P(-5, 5, 0)]
fl.CreatePointsAttr(Vt.Vec3fArray([Gf.Vec3f(*v) for v in c]))
fl.CreateFaceVertexCountsAttr([4])
fl.CreateFaceVertexIndicesAttr([0, 1, 2, 3])
fl.CreateExtentAttr(Vt.Vec3fArray([Gf.Vec3f(*c[0]), Gf.Vec3f(*c[2])]))
fl.CreateDisplayColorAttr([Gf.Vec3f(0.5, 0.5, 0.5)])
fl.CreateDoubleSidedAttr(True)

seat_asset = None
if args.seat_asset:
    # a chair asset: /World/Seat (rotated by --seat-yaw) > Chair (reference, shifted so its bbox centre is at 0, 0)
    seat_asset = args.seat_asset
    if seat_asset.startswith("/Isaac/"):
        from isaacsim.storage.native import get_assets_root_path
        seat_asset = get_assets_root_path() + seat_asset
    if not Z:
        sys.exit("--seat-asset needs --up Z")
    seat = UsdGeom.Xform.Define(stage, "/World/Seat")
    sx = UsdGeom.Xformable(seat)
    sx.AddTranslateOp().Set(P(0, 0, 0))
    sx.AddRotateXYZOp().Set(yaw_rot(args.seat_yaw))
    chair = UsdGeom.Xform.Define(stage, "/World/Seat/Chair")
    chair.GetPrim().GetReferences().AddReference(seat_asset)
    for _ in range(5):
        app.update()
    rng = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ["default", "render"]).ComputeLocalBound(
        chair.GetPrim()).ComputeAlignedRange()
    cx, cy = (rng.GetMin()[0] + rng.GetMax()[0]) / 2, (rng.GetMin()[1] + rng.GetMax()[1]) / 2
    UsdGeom.Xformable(chair).AddTranslateOp().Set(Gf.Vec3d(-cx, -cy, 0))
    seat_bbox = [list(rng.GetMin()), list(rng.GetMax())]
    print("[repro] seat asset", seat_asset, "bbox", seat_bbox, flush=True)
else:
    # seat: a 0.5 m x 0.5 m x 0.45 m box at the origin, facing +x rotated by --seat-yaw
    SEAT_H = 0.45
    seat = UsdGeom.Cube.Define(stage, "/World/Seat")
    seat.CreateSizeAttr(1.0)
    seat.CreateDisplayColorAttr([Gf.Vec3f(0.6, 0.3, 0.1)])
    sx = UsdGeom.Xformable(seat)
    sx.AddTranslateOp().Set(P(0, 0, SEAT_H / 2))
    sx.AddRotateXYZOp().Set(yaw_rot(args.seat_yaw))
    sx.AddScaleOp().Set(Gf.Vec3f(0.5 * U, 0.5 * U, SEAT_H * U) if Z else Gf.Vec3f(0.5 * U, SEAT_H * U, 0.5 * U))
seat_prim = seat.GetPrim()

# Sit effector (BehaviorPropAPI + Behavior/Sit + Behavior/Sit_Hips), as in the sample stage
fy = math.radians(args.seat_yaw)
fx_, fy_ = math.cos(fy), math.sin(fy)  # seat facing in the floor plane
seat_prim.AddAppliedSchema("BehaviorPropAPI")
beh = UsdGeom.Scope.Define(stage, "/World/Seat/Behavior")
sit_eff = stage.DefinePrim("/World/Seat/Behavior/Sit", "BehaviorTaskEffectors")
sit_eff.AddAppliedSchema("BehaviorTaskEffectorAPI")
sit_eff.CreateAttribute("behavior:task", Sdf.ValueTypeNames.Token, custom=False).Set("Sit")
hips = UsdGeom.Xform.Define(stage, "/World/Seat/Behavior/Sit_Hips")
hx = UsdGeom.Xformable(hips)
hip_world = (args.hips_forward * fx_, args.hips_forward * fy_, args.hips_height)
# the character is Y-up with forward +Z: the effector's frame has to look along the seat facing
if Z:
    hip_rot = Gf.Vec3d(90.0, 0.0, args.seat_yaw + 90.0)
else:
    hip_rot = Gf.Vec3d(0.0, args.seat_yaw + 90.0, 0.0)
if args.hips == "world":
    hx.SetResetXformStack(True)
    hx.AddTranslateOp().Set(P(*hip_world))
    hx.AddRotateXYZOp().Set(hip_rot)
else:
    # local to the seat (translate / rotate / scale above): undo the scale, and express the offset in the seat frame
    inv = UsdGeom.XformCache().GetLocalToWorldTransform(seat_prim).GetInverse()
    m = Gf.Matrix4d().SetRotate(Gf.Rotation(Gf.Vec3d(1, 0, 0), hip_rot[0]) * Gf.Rotation(Gf.Vec3d(0, 1, 0), hip_rot[1])
                                * Gf.Rotation(Gf.Vec3d(0, 0, 1), hip_rot[2]))
    m.SetTranslateOnly(P(*hip_world))
    hx.AddTransformOp().Set(m * inv)
sit_eff.CreateRelationship("behavior:task:effectorHips", custom=False).SetTargets([hips.GetPath()])
seat_prim.CreateRelationship("behavior:task:effectors", custom=False).SetTargets([sit_eff.GetPath()])

# navmesh volume over the floor
v = stage.DefinePrim("/World/NavMeshVolume", "NavMeshVolume")
v.AddAppliedSchema("NavMeshAreaAPI")
v.CreateAttribute("extent", Sdf.ValueTypeNames.Float3Array, custom=False).Set(
    Vt.Vec3fArray([(-0.5, -0.5, -0.5), (0.5, 0.5, 0.5)]))
v.CreateAttribute("nav:area", Sdf.ValueTypeNames.String, custom=False).Set("Walkable")
vx = UsdGeom.Xformable(v)
vx.AddTranslateOp().Set(P(0, 0, 1.0))
vx.AddScaleOp().Set(Gf.Vec3f(10 * U, 10 * U, 2.4 * U) if Z else Gf.Vec3f(10 * U, 2.4 * U, 10 * U))

if not Z:  # the navmesh defaults are in metres; give the cm values of omni.anim.behavior.core's sit test stage
    layer = stage.GetRootLayer()
    layer.customLayerData = {**layer.customLayerData, "navmeshSettings": {
        "agentMaxFloorSlope": 20.0, "agentMaxRadius": 50.0, "agentMaxStepHeight": 25.0, "agentMinHeight": 200.0,
        "agentMinIslandRadius": 500.0, "agentMinRadius": 20.0, "agentSamplingDistance": 20.0}}

light = UsdLux.DistantLight.Define(stage, "/World/Light")
light.CreateIntensityAttr(3000)
UsdLux.DomeLight.Define(stage, "/World/Dome").CreateIntensityAttr(500)
for _ in range(10):
    app.update()

inav = nav.acquire_interface()
bake_ok = bool(inav.start_navmesh_baking_and_wait())
if not bake_ok:
    print("[repro] navmesh bake failed", flush=True)

carb.settings.get_settings().set("/app/player/useFixedTimeStepping", True)
tl = omni.timeline.get_timeline_interface()
tl.set_play_every_frame(True)
tl.set_end_time(100000)
fps = tl.get_time_codes_per_second()
tl.play()
for _ in range(10):
    app.update()

spx, spy = (float(s) for s in args.spawn.split(","))
UsdGeom.Xform.Define(stage, "/World/Agents")
omni.kit.commands.execute(
    "CreateBehaviorAgentCommand", character_prim_path=Sdf.Path("/World/Agents/A0"),
    character_asset_url=f"{ASSETS}/Characters/Human/Default.usd",
    motion_library_prim_path=Sdf.Path("/World/Agents/HumanMotionLibrary"),
    motion_library_asset_url=f"{ASSETS}/MotionLibrary/Human/HumanMotionLibrary.usd",
    position=P(spx, spy, 0.0), motion_library_skeleton_rig="Human")
for _ in range(60):
    app.update()
while ctx.get_stage_loading_status()[2] > 0:
    app.update()
bs = bh.acquire_interface()
sr = next((q for q in Usd.PrimRange(stage.GetPrimAtPath("/World/Agents/A0")) if q.GetTypeName() == "SkelRoot"), None)
agent = None
for _ in range(600):
    agent = bs.get_agent(str(sr.GetPath())) if sr else None
    if agent:
        break
    app.update()
if not agent:
    print("[repro] agent not found", flush=True)
    app.close()
    sys.exit(1)

# Hips joint: index lookup + world transform (API varies; tried in order, the one that works is reported)
hips_idx = None
try:
    hips_idx = agent.get_joint_index("Hips")
except Exception as e:  # noqa: BLE001
    print("[repro] get_joint_index failed:", e)


def hips_world():
    """World translation of the Hips joint (get_joint_world_transform fills carb.Float3 / carb.Float4)."""
    if hips_idx is None or hips_idx < 0:
        return None
    t, r = carb.Float3(0, 0, 0), carb.Float4(0, 0, 0, 1)
    ok = agent.get_joint_world_transform(hips_idx, t, r)
    return (t[0], t[1], t[2]) if ok else None


FOOT_JOINTS = ("LeftFoot", "RightFoot", "LeftToeBase", "RightToeBase", "LeftToe", "RightToe",
               "LeftToe_End", "RightToe_End", "LeftToeEnd", "RightToeEnd")
feet_idx = {}
if args.feet:
    for name in FOOT_JOINTS:
        try:
            i = agent.get_joint_index(name)
        except Exception:  # noqa: BLE001
            i = None
        if i is not None and i >= 0:
            feet_idx[name] = i
    print("[repro] foot joints found:", feet_idx, flush=True)
feet_rows = []


def joint_world(i):
    t, r = carb.Float3(0, 0, 0), carb.Float4(0, 0, 0, 1)
    return floor_xy((t[0], t[1], t[2])) if agent.get_joint_world_transform(i, t, r) else (float("nan"),) * 3


def quat_xyzw(q):
    """The rotation as (x, y, z, w) whatever get_world_rotation returns."""
    if isinstance(q, (Gf.Quatd, Gf.Quatf)):
        im = q.GetImaginary()
        return float(im[0]), float(im[1]), float(im[2]), float(q.GetReal())
    vals = [float(c) for c in q]
    return tuple(vals)  # carb.Float4 is (x, y, z, w)


def fwd_from_quat(x, y, z, w):
    """World image of the character's local +Z (its forward), as the floor-plane yaw [rad]."""
    v = (2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y))
    fx, fy, _ = floor_xy(Gf.Vec3d(*v))
    return math.atan2(fy, fx)


front = (0.6 * fx_, 0.6 * fy_)
if args.record:
    (out / "png").mkdir(exist_ok=True)
    try:
        from isaacsim.core.utils.viewports import set_camera_view
        # in front of the seat and to its left, looking at the seat
        if args.camera == "feet":
            # knee high (0.5 m), 1.6 m from the floor 0.45 m in front of the seat, 60 deg to the seat's right
            a = math.radians(args.seat_yaw - 60.0)
            tx, ty = 0.45 * fx_, 0.45 * fy_
            eye, target = P(tx + 1.6 * math.cos(a), ty + 1.6 * math.sin(a), 0.5), P(tx, ty, 0.1)
        else:
            a = math.radians(args.seat_yaw + 50.0)
            eye, target = P(3.0 * math.cos(a), 3.0 * math.sin(a), 1.8), P(0, 0, 0.6)
        set_camera_view(eye=list(eye), target=list(target), camera_prim_path="/OmniverseKit_Persp")
    except Exception as e:  # noqa: BLE001
        print("[repro] camera setup failed:", e)
    for _ in range(120):  # shader warm-up
        app.update()
    try:  # camera, so that world points can be projected onto the PNGs (column-vector view matrix, row-major)
        cam = UsdGeom.Camera(stage.GetPrimAtPath("/OmniverseKit_Persp"))
        gc = cam.GetCamera(Usd.TimeCode.Default())
        m = UsdGeom.Xformable(cam.GetPrim()).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
        (out / "camera.json").write_text(json.dumps({
            "camera": args.camera, "width": 1280, "height": 720, "stage_m_per_unit": 1.0 / U, "up": args.up,
            "focal_length": gc.focalLength, "horizontal_aperture": gc.horizontalAperture,
            "vertical_aperture": gc.verticalAperture,
            "cam_to_world_rows": [[float(m[i][j]) for j in range(4)] for i in range(4)]}, indent=2))
    except Exception as e:  # noqa: BLE001
        print("[repro] camera.json failed:", e)
for _ in range(60):
    app.update()
sit_issued = None
if args.approach == "move_to":
    task = agent.move_to(P(front[0], front[1], 0.0))
    phase = "move"
else:
    task = agent.sit(str(seat_prim.GetPath()))
    phase = "sit"
    sit_issued = 0
rows = []
ran = False
seated_at = None
still = None
status = ""
diag = {}
for f in range(int(fps * args.seconds)):
    app.update()
    st = str(agent.get_task_status(task)).split(".")[-1]
    ran = ran or st == "RUNNING"
    if phase == "move" and st in TERM and (ran or st != "SUCCEEDED" or f > 30):
        status = "move " + st
        if st == "SUCCEEDED" and args.settle > 0:
            phase, settle_until = "settle", f + round(args.settle * fps)
        elif st == "SUCCEEDED":
            task = agent.sit(str(seat_prim.GetPath()))
            sit_issued = len(rows)
            phase = "sit"
        else:
            phase = "done"
    elif phase == "settle" and f >= settle_until:
        task = agent.sit(str(seat_prim.GetPath()))
        sit_issued = len(rows)
        phase = "sit"
    p = floor_xy(agent.get_world_translation())
    q = agent.get_world_rotation()
    if not diag:
        diag["get_world_rotation_type"] = type(q).__name__
        diag["get_world_rotation_first"] = str(q)
        try:
            diag["get_facing_direction_first"] = str(agent.get_facing_direction())
        except Exception as e:  # noqa: BLE001
            diag["get_facing_direction_first"] = f"error {e}"
    qx, qy, qz, qw = quat_xyzw(q)
    yaw_q = fwd_from_quat(qx, qy, qz, qw)
    try:
        fd = floor_xy(agent.get_facing_direction())
        yaw_f = math.atan2(fd[1], fd[0])
    except Exception:  # noqa: BLE001
        yaw_f = float("nan")
    h = hips_world()
    hp = floor_xy(h) if h is not None else (float("nan"),) * 3
    if phase == "sit":
        d = math.hypot(p[0] - hip_world[0], p[1] - hip_world[1])
        if d <= 0.10 and rows and math.dist((rows[-1]["root_x"], rows[-1]["root_y"]), p[:2]) <= 0.002:
            still = f if still is None else still
            if f - still >= int(fps * 0.5):
                phase, seated_at, status = "after", len(rows), "sat"
        else:
            still = None
        if st in TERM and st != "SUCCEEDED":
            phase, status = "done", "sit " + st
    elif phase == "after" and len(rows) >= seated_at + int(fps * args.after_sit):
        phase = "done"
    rows.append({"frame": len(rows), "t": round(len(rows) / fps, 4), "task": st,
                 "phase": "walk" if sit_issued is None else "sit",
                 "root_x": p[0], "root_y": p[1], "root_h": p[2], "hips_x": hp[0], "hips_y": hp[1], "hips_h": hp[2],
                 "yaw_facing_deg": math.degrees(yaw_f), "yaw_quat_deg": math.degrees(yaw_q)})
    if feet_idx:
        fr = {"frame": len(rows) - 1}
        for name, i in feet_idx.items():
            fx, fy, fh = joint_world(i)
            fr.update({f"{name}_x": fx, f"{name}_y": fy, f"{name}_h": fh})
        feet_rows.append(fr)
    if args.record:
        spans = [tuple(int(s) for s in r.split(":")) for r in args.record.split(",")]
        a = spans[0][0]
        n = len(rows) - 1
        if n == a and "cam" not in diag:
            diag["cam"] = True
        shown = n - args.capture_lag  # the frame this capture shows
        if any(a_ <= shown <= b_ for a_, b_ in spans):
            from omni.kit.viewport.utility import capture_viewport_to_file, get_active_viewport
            capture_viewport_to_file(get_active_viewport(), str(out / "png" / f"{shown:05d}.png"))
    if phase == "done":
        break

# ---------------------------------------------------------------- numbers
SLIDE_SPEED, WINDOW = 0.25, 0.2  # [m/s], [s]: the same metric as the original report (smoothed speed across facing)
half = max(1, round(WINDOW * fps / 2))
n = len(rows)
for i, r in enumerate(rows):
    lo, hi = max(0, i - half), min(n - 1, i + half)
    b = math.radians(r["yaw_facing_deg"])
    for key in ("root", "hips"):
        if i == 0:
            r[f"{key}_lat_seat_step"] = r[f"{key}_along_seat_step"] = 0.0
        else:
            dx = r[f"{key}_x"] - rows[i - 1][f"{key}_x"]
            dy = r[f"{key}_y"] - rows[i - 1][f"{key}_y"]
            r[f"{key}_lat_seat_step"] = -dx * fy_ + dy * fx_  # across the seat facing (signed, + = seat's left)
            r[f"{key}_along_seat_step"] = dx * fx_ + dy * fy_
        if hi > lo:
            vx = (rows[hi][f"{key}_x"] - rows[lo][f"{key}_x"]) * fps / (hi - lo)
            vy = (rows[hi][f"{key}_y"] - rows[lo][f"{key}_y"]) * fps / (hi - lo)
            r[f"{key}_lat_speed_body"] = abs(-vx * math.sin(b) + vy * math.cos(b))  # across the body facing
        else:
            r[f"{key}_lat_speed_body"] = 0.0


def ranges(idx):
    out_ = []
    for i in idx:
        if out_ and i == out_[-1][1] + 1:
            out_[-1][1] = i
        else:
            out_.append([i, i])
    return out_


summary = {"status": status, "frames": n, "fps": fps, "sit_issued_frame": sit_issued, "seated_frame": seated_at,
           "bake_ok": bake_ok, "args": vars(args), "seat_facing_deg": args.seat_yaw,
           "sit_hips_world_m": hip_world, "diag": diag,
           **({"seat_asset": seat_asset, "seat_asset_bbox_m": seat_bbox} if seat_asset else {}), "hips_joint_index": hips_idx,
           "versions": {e: em.get_enabled_extension_id(e) for e in EXTS},
           "metric": f"lateral speed across the body facing, centred moving average over {WINDOW} s, > {SLIDE_SPEED} m/s"}
try:
    import isaacsim
    summary["versions"]["isaacsim"] = getattr(isaacsim, "__version__", None)
except Exception:  # noqa: BLE001
    pass
if sit_issued is not None:
    for key in ("root", "hips"):
        sl = [r["frame"] for r in rows[sit_issued:] if r[f"{key}_lat_speed_body"] > SLIDE_SPEED]
        rs = []
        for a, b in ranges(sl):
            lat = sum(rows[k][f"{key}_lat_seat_step"] for k in range(a, b + 1))
            # lateral displacement across the body facing over the range
            bf = math.radians(rows[a]["yaw_facing_deg"])
            dx = rows[b][f"{key}_x"] - rows[max(a - 1, 0)][f"{key}_x"]
            dy = rows[b][f"{key}_y"] - rows[max(a - 1, 0)][f"{key}_y"]
            rs.append({"start": a, "end": b, "frames": b - a + 1,
                       "frames_after_sit": [a - sit_issued, b - sit_issued],
                       "lateral_move_across_seat_m": round(lat, 4),
                       "lateral_move_across_body_m": round(-dx * math.sin(bf) + dy * math.cos(bf), 4),
                       "max_lat_speed_m_s": round(max(rows[k][f"{key}_lat_speed_body"] for k in range(a, b + 1)), 3),
                       "yaw_change_deg": round((rows[b]["yaw_facing_deg"] - rows[a]["yaw_facing_deg"] + 180) % 360 - 180, 1)})
        summary[f"{key}_sit_slide_ranges"] = rs
        seg = rows[sit_issued:]
        summary[f"{key}_sit_max_lat_seat_step_m"] = round(max(abs(r[f"{key}_lat_seat_step"]) for r in seg), 4)
    if seated_at is not None:
        aft = rows[seated_at:]
        for key in ("root", "hips"):
            summary[f"{key}_drift_after_seated_m"] = round(math.hypot(aft[-1][f"{key}_x"] - aft[0][f"{key}_x"],
                                                                    aft[-1][f"{key}_y"] - aft[0][f"{key}_y"]), 4)
        summary["root_final_offset_from_sit_hips_m"] = round(math.hypot(rows[-1]["root_x"] - hip_world[0],
                                                                        rows[-1]["root_y"] - hip_world[1]), 4)
    # do the two headings agree? (quaternion-derived vs get_facing_direction)
    dif = [abs((r["yaw_quat_deg"] - r["yaw_facing_deg"] + 180) % 360 - 180) for r in rows
           if not math.isnan(r["yaw_facing_deg"])]
    summary["max_yaw_quat_vs_facing_deg"] = round(max(dif), 2) if dif else None

with open(out / "frames.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
    w.writeheader()
    for r in rows:
        w.writerow({k: (round(v, 5) if isinstance(v, float) else v) for k, v in r.items()})
(out / "summary.json").write_text(json.dumps(summary, indent=2))
if feet_rows:
    with open(out / "feet.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(feet_rows[0].keys()))
        w.writeheader()
        for r in feet_rows:
            w.writerow({k: (round(v, 5) if isinstance(v, float) else v) for k, v in r.items()})
print("[repro] summary", json.dumps({k: summary.get(k) for k in (
    "status", "frames", "sit_issued_frame", "seated_frame", "root_sit_slide_ranges", "hips_sit_slide_ranges",
    "max_yaw_quat_vs_facing_deg")}), flush=True)
if args.record:
    for _ in range(120):
        app.update()
tl.stop()
app.close()
