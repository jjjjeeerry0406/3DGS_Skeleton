"""Keep only the person's Gaussians from a full-scene 3DGS, then make it upright (+Y up), feet at y=0.

A Gaussian is kept when its center projects inside the person mask in >= --ratio of the views that see it
(visual-hull carving). "Up" = mean of the COLMAP cameras' image-up vectors. Also writes per-camera
roll/pitch (degrees) relative to that up direction -> camera_tilt.csv.

python carve_gs.py --scene DATA --ply point_cloud.ply --masks MASKDIR --out person.ply [--height 1.38]
"""
import argparse
import csv
import os
import sys

import numpy as np
from PIL import Image
from plyfile import PlyData, PlyElement

sys.path.insert(0, os.path.expanduser("~/gs_all_test/FastGS"))
from scene.colmap_loader import qvec2rotmat, read_extrinsics_binary, read_intrinsics_binary  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("--scene", required=True, help="COLMAP undistorted dir with sparse/0")
p.add_argument("--ply", required=True)
p.add_argument("--masks", required=True, help="person masks of the undistorted images (<stem>.png)")
p.add_argument("--out", required=True)
p.add_argument("--ratio", type=float, default=0.7)
p.add_argument("--strict_ratio", type=float, default=0,
               help="(2026-12-16) >0: Gaussians with ratio <= r < strict_ratio are 'weak' (e.g. arms that rembg drops in "
                    "some views); weak ones in the floor band (feet level) are all dropped (removes the floor)")
p.add_argument("--floor_frac", type=float, default=0.15, help="floor band = lowest floor_frac of the strong body height")
p.add_argument("--min_views", type=int, default=6)
p.add_argument("--min_opacity", type=float, default=0.05)
p.add_argument("--radius", type=float, default=0.45)
p.add_argument("--height", type=float, default=1.38, help="rescale to this height (m); 0 = keep")
p.add_argument("--ring_m", type=float, default=0, help="metric camera-ring radius (m); >0: scale = ring_m / ring radius (overrides --height)")
p.add_argument("--no_sh_rotate", action="store_true", help="(2026-12-16) old behaviour: leave f_rest_* in the COLMAP frame")
p.add_argument("--keep_frame", action="store_true", help="write the kept Gaussians in the original COLMAP frame (no rotation/scale)")
args = p.parse_args()

extr = read_extrinsics_binary(os.path.join(args.scene, "sparse/0/images.bin"))
intr = read_intrinsics_binary(os.path.join(args.scene, "sparse/0/cameras.bin"))

ply = PlyData.read(args.ply)
v = ply.elements[0].data
xyz = np.stack([v["x"], v["y"], v["z"]], 1).astype(np.float64)
opa = 1 / (1 + np.exp(-v["opacity"]))
n = len(xyz)
seen = np.zeros(n, np.int32)
inside = np.zeros(n, np.int32)

ups, tilt_rows, centers, fwds = [], [], [], []
for e in extr.values():
    R, t = qvec2rotmat(e.qvec), e.tvec
    cam = intr[e.camera_id]
    fx, fy, cx, cy = (cam.params[0], cam.params[1], cam.params[2], cam.params[3]) if cam.model == "PINHOLE" \
        else (cam.params[0], cam.params[0], cam.params[1], cam.params[2])
    ups.append(-R[1])  # camera -y axis (image up) in world coords
    centers.append(-R.T @ t)
    fwds.append(R[2])
    stem = os.path.splitext(e.name)[0]
    m = np.asarray(Image.open(os.path.join(args.masks, stem + ".png")).convert("L"))
    s = m.shape[1] / cam.width
    pc = xyz @ R.T + t
    z = pc[:, 2]
    u = (fx * pc[:, 0] / z + cx) * s
    w = (fy * pc[:, 1] / z + cy) * s
    ok = (z > 0) & (u >= 0) & (w >= 0) & (u < m.shape[1] - 1) & (w < m.shape[0] - 1)
    seen += ok
    inside[ok] += m[w[ok].astype(int), u[ok].astype(int)] > 127
    tilt_rows.append((e.name, R))

up = np.mean(ups, 0)
up /= np.linalg.norm(up)
keep = (seen >= args.min_views) & (inside >= args.ratio * seen) & (opa >= args.min_opacity)
print(f"kept {keep.sum()} / {n} Gaussians")

def _num_key(r):  # "17.jpg" -> 17; "17_r90.jpg" (rotated photo) sorts by its leading number
    import re
    m = re.match(r"\d+", os.path.splitext(r[0])[0])
    return (int(m.group()) if m else 1 << 30, r[0])


# per-camera roll / pitch w.r.t. the rig's up direction
os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)   # 2026-12-18: new TAG dirs do not exist yet (p1217 runs died here)
with open(os.path.join(os.path.dirname(args.out), "camera_tilt.csv"), "w", newline="") as fp:
    wr = csv.writer(fp)
    wr.writerow(["name", "roll_deg", "pitch_deg"])
    for name, R in sorted(tilt_rows, key=_num_key):
        uc = R @ up  # world up in camera coords (x right, y down, z forward)
        roll = np.degrees(np.arctan2(uc[0], -uc[1]))
        pitch = np.degrees(np.arcsin(np.clip(-uc[2], -1, 1)))  # >0: camera looks down (relative to mean camera up)
        wr.writerow([name, round(roll, 2), round(pitch, 2)])

# rotate up -> +Y
yax = up
xax = np.cross([0, 0, 1.0], yax) if abs(yax[2]) < 0.9 else np.cross([1.0, 0, 0], yax)
xax /= np.linalg.norm(xax)
zax = np.cross(xax, yax)
Rw = np.stack([xax, yax, zax])  # rows: new axes in old coords
P = xyz[keep] @ Rw.T
# the person stands at the centre of the camera ring; bystanders (also segmented by the human-seg model)
# stand outside it -> keep only Gaussians within --radius * (median camera distance) of the ring's look-at point
A = np.stack([np.eye(3) - np.outer(f, f) for f in fwds])
b = np.stack([a @ c for a, c in zip(A, centers)])
target = np.linalg.lstsq(A.reshape(-1, 3), b.reshape(-1), rcond=None)[0] @ Rw.T
Cr = np.array(centers) @ Rw.T
cam_dist = np.median(np.linalg.norm(Cr[:, [0, 2]] - target[[0, 2]], axis=1))
r = np.linalg.norm(P[:, [0, 2]] - target[[0, 2]], axis=1)
inring = r < args.radius * cam_dist
print(f"ring radius {cam_dist:.3f}; inside {inring.sum()} / {len(P)}")
med = np.median(P[inring][:, [0, 2]], 0)
lo, hi = np.percentile(P[inring][:, 1], [0.1, 99.9])
good = inring & (P[:, 1] > lo) & (P[:, 1] < hi)
if args.strict_ratio > args.ratio:
    rk = (inside / np.maximum(seen, 1))[keep]
    strong = good & (rk >= args.strict_ratio)
    weak = good & ~strong
    y0, y1 = np.percentile(P[strong][:, 1], [0.1, 99.9]); band = weak & (P[:, 1] < y0 + args.floor_frac * (y1 - y0))
    drop = band
    good &= ~drop
    print(f"weak (ratio {args.ratio}-{args.strict_ratio}) {weak.sum()}, dropped in floor band {drop.sum()}")
P = P[good]
idx = np.flatnonzero(keep)[good]
if args.keep_frame:
    PlyData([PlyElement.describe(v[idx].copy(), "vertex")]).write(args.out)
    print(f"wrote {args.out} ({len(idx)} Gaussians, COLMAP frame)")
    sys.exit(0)
scale = 1.0
if args.ring_m > 0:
    scale = args.ring_m / cam_dist
    print(f"scale from camera ring {args.ring_m} m -> height {(P[:, 1].max() - P[:, 1].min()) * scale:.3f} m")
elif args.height > 0:
    scale = args.height / (P[:, 1].max() - P[:, 1].min())
P = (P - [med[0], P[:, 1].min(), med[1]]) * scale
print(f"after cleanup {len(P)}; height before scale {(P[:, 1].max()) / scale:.3f}; scale {scale:.4f}")

out = v[idx].copy()
out["x"], out["y"], out["z"] = P[:, 0], P[:, 1], P[:, 2]
for k in ("scale_0", "scale_1", "scale_2"):
    out[k] = out[k] + np.log(scale)
# rotate quaternions (w,x,y,z): q' = q_R * q
from scene.colmap_loader import rotmat2qvec  # noqa: E402

a0, a1, a2, a3 = rotmat2qvec(Rw)  # (w,x,y,z)
q = np.stack([out["rot_0"], out["rot_1"], out["rot_2"], out["rot_3"]], 1).astype(np.float64)
q /= np.linalg.norm(q, axis=1, keepdims=True)
b0, b1, b2, b3 = q.T
out["rot_0"] = a0 * b0 - a1 * b1 - a2 * b2 - a3 * b3
out["rot_1"] = a0 * b1 + a1 * b0 + a2 * b3 - a3 * b2
out["rot_2"] = a0 * b2 - a1 * b3 + a2 * b0 + a3 * b1
out["rot_3"] = a0 * b3 + a1 * b2 - a2 * b1 + a3 * b0
# 2026-12-16: rotate higher-order SH (f_rest_*) with the splats too (before this they stayed in the COLMAP frame,
# so view-dependent color in the carved model / Unreal export was off by the carve rotation, 120-162 deg)
nrest = sum(n.startswith("f_rest_") for n in out.dtype.names)
if nrest and not args.no_sh_rotate:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from shrot import rotate_f_rest  # noqa: E402
    F = rotate_f_rest(np.stack([out["f_rest_%d" % j] for j in range(nrest)], 1).astype(np.float64), Rw)
    for j in range(nrest):
        out["f_rest_%d" % j] = F[:, j]
    print(f"rotated SH bands 1-3 ({nrest} coefficients) with the carve rotation")
PlyData([PlyElement.describe(out, "vertex")]).write(args.out)
np.savetxt(os.path.join(os.path.dirname(args.out), "align_R_scale.txt"), np.vstack([Rw, [scale, 0, 0]]))
print("wrote", args.out)
