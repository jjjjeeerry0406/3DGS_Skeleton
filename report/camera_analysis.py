"""Camera rig analysis from COLMAP: floor plane (RANSAC on sparse points) -> per-camera roll/pitch/height,
distance to subject; writes camera_tilt.csv and a layout figure."""
import csv, os, sys
import numpy as np
sys.path.insert(0, os.path.expanduser("~/gs_all_test/FastGS"))
from scene.colmap_loader import qvec2rotmat, read_extrinsics_binary, read_intrinsics_binary, read_points3D_binary

S = os.path.expanduser("~/fbody_3dgs/gs_grandma/21285/sparse/0")
OUT = os.path.expanduser("~/fbody_3dgs/report")
extr = read_extrinsics_binary(f"{S}/images.bin"); intr = read_intrinsics_binary(f"{S}/cameras.bin")
xyz, rgb, err = read_points3D_binary(f"{S}/points3D.bin")
cams = []
for e in extr.values():
    R = qvec2rotmat(e.qvec); C = -R.T @ e.tvec
    cams.append(dict(name=e.name, R=R, C=C, up=-R[1], fwd=R[2], f=intr[e.camera_id].params[0], w=intr[e.camera_id].width, h=intr[e.camera_id].height))
up_cam = np.mean([c["up"] for c in cams], 0); up_cam /= np.linalg.norm(up_cam)
# RANSAC floor: plane whose normal is within 30deg of camera-mean up, with most inliers, below the cameras
rng = np.random.default_rng(0); best = (0, None)
scale = np.median(np.linalg.norm(np.array([c["C"] for c in cams]) - np.median(xyz, 0), axis=1))
th = 0.01 * scale
for _ in range(4000):
    p = xyz[rng.choice(len(xyz), 3, replace=False)]
    n = np.cross(p[1] - p[0], p[2] - p[0]); nn = np.linalg.norm(n)
    if nn < 1e-9: continue
    n /= nn
    if n @ up_cam < 0: n = -n
    if n @ up_cam < np.cos(np.radians(30)): continue
    d = (xyz - p[0]) @ n
    k = (np.abs(d) < th).sum()
    if k > best[0]: best = (k, (n, p[0]))
n, p0 = best[1]
inl = np.abs((xyz - p0) @ n) < th
# refine with SVD
q = xyz[inl]; cq = q.mean(0); n = np.linalg.svd(q - cq)[2][-1]; n = n if n @ up_cam > 0 else -n; p0 = cq
print(f"floor inliers {inl.sum()} / {len(xyz)}; angle(floor normal, mean camera up) = {np.degrees(np.arccos(n @ up_cam)):.2f} deg")
# subject: sparse points above floor near the centroid of where cameras look
A = np.stack([np.eye(3) - np.outer(c["fwd"], c["fwd"]) for c in cams]); b = np.stack([a @ c["C"] for a, c in zip(A, cams)])
target = np.linalg.lstsq(A.reshape(-1, 3), b.reshape(-1), rcond=None)[0]
# metric scale: person height ~1.38 m measured on the photogrammetry mesh; use subject points
h_t = (target - p0) @ n
rows = []
for c in cams:
    uc = c["R"] @ n
    roll = np.degrees(np.arctan2(uc[0], -uc[1]))
    pitch = np.degrees(np.arcsin(np.clip(uc[2], -1, 1)))  # <0: camera looks down, >0: looks up
    rows.append(dict(name=c["name"], roll_deg=round(roll, 2), pitch_deg=round(pitch, 2),
                     height=round(float((c["C"] - p0) @ n), 4), dist=round(float(np.linalg.norm(c["C"] - target)), 4),
                     fx=round(c["f"], 1)))
rows.sort(key=lambda r: int(r["name"][:-4]))
with open(f"{OUT}/camera_tilt.csv", "w", newline="") as fp:
    w = csv.DictWriter(fp, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
roll = np.array([r["roll_deg"] for r in rows]); pitch = np.array([r["pitch_deg"] for r in rows])
print("roll: mean %.2f  std %.2f  |roll|>5: %d  |roll|>10: %d  max %.1f" % (roll.mean(), roll.std(), (abs(roll) > 5).sum(), (abs(roll) > 10).sum(), abs(roll).max()))
print("pitch: min %.1f max %.1f" % (pitch.min(), pitch.max()))
print("fx range", min(r["fx"] for r in rows), max(r["fx"] for r in rows))
np.savez(f"{OUT}/cams.npz", C=np.array([c["C"] for c in cams]), names=[c["name"] for c in cams], n=n, p0=p0, target=target,
         fwd=np.array([c["fwd"] for c in cams]), pts=xyz[::5], rgb=rgb[::5])
