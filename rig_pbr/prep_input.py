"""Step 1: MatSpray PBR model -> plain 3DGS .ply that Make-It-Animatable can read (Y up).

python prep_input.py <MatSpray point_cloud.ply> <up.txt> <out dir>
Writes <out>/pbr_input.ply (x y z opacity scale rot f_dc, rotated so the model's up is +Y, same Gaussian order)
and <out>/align.npy (4x4, original -> aligned).
"""
import os
import sys

import numpy as np
from plyfile import PlyData, PlyElement

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from quat import mat2quat, qmul, qnorm  # noqa: E402

src, up_txt, out = sys.argv[1:4]
os.makedirs(out, exist_ok=True)
v = PlyData.read(src)["vertex"].data
xyz = np.stack([v["x"], v["y"], v["z"]], 1).astype(np.float64)
up = np.array([float(x) for x in open(up_txt).read().replace(",", " ").split()])
up /= np.linalg.norm(up)
y = np.array([0, 1.0, 0])
ax = np.cross(up, y)
s, c = np.linalg.norm(ax), up @ y
K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]]) / max(s, 1e-12)
ang = np.arctan2(s, c)
R = np.eye(3) + np.sin(ang) * K + (1 - np.cos(ang)) * K @ K
A = np.eye(4)
A[:3, :3] = R
A[:3, 3] = -R @ np.median(xyz, 0)

new = xyz @ R.T + A[:3, 3]
q = qnorm(np.stack([v[f"rot_{i}"] for i in range(4)], 1).astype(np.float64))
q = qmul(np.broadcast_to(mat2quat(R), q.shape), q)
names = ["x", "y", "z", "opacity", "scale_0", "scale_1", "scale_2", "rot_0", "rot_1", "rot_2", "rot_3",
         "f_dc_0", "f_dc_1", "f_dc_2"]
arr = np.empty(len(v), dtype=[(n, "f4") for n in names])
arr["x"], arr["y"], arr["z"] = new.T
for n in ["opacity", "scale_0", "scale_1", "scale_2", "f_dc_0", "f_dc_1", "f_dc_2"]:
    arr[n] = v[n]
for i in range(4):
    arr[f"rot_{i}"] = q[:, i]
PlyData([PlyElement.describe(arr, "vertex")]).write(f"{out}/pbr_input.ply")
np.save(f"{out}/align.npy", A)
h = new[:, 1]
print(f"{len(v)} gaussians, up {np.round(up, 3)} -> +Y, height span {np.percentile(h, 99.5) - np.percentile(h, 0.5):.3f}")
