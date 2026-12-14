"""Step 7 (for Unreal): posed MatSpray frames -> Unreal-ready hybrid PBR+SH .ply per frame.

~/MatSpray/venv/bin/python bake_frames_ue.py <baked pbr_sh.ply> <MatSpray point_cloud.ply> <frames dir> <out dir>
The baked model (bake_pbr_ply.py output, same Gaussian order as the MatSpray model) already holds albedo /
roughness / metallic / SH per Gaussian; those do not change with the pose. Per frame this copies it and replaces
x y z and rot with the posed values, and rotates the baked normals by each Gaussian's pose rotation.
Writes <out>/frame_NNN.ply (numbered from 0, ready for a GS 4D Sequence).
"""
import glob
import os
import sys

import numpy as np
from plyfile import PlyData, PlyElement

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from quat import qmul, qnorm  # noqa: E402

baked_p, src_p, frames_dir, out = sys.argv[1:5]
os.makedirs(out, exist_ok=True)
baked = PlyData.read(baked_p)["vertex"].data
src = PlyData.read(src_p)["vertex"].data
assert len(baked) == len(src)
for k in ("x", "y", "z", "opacity", "scale_0"):
    assert np.array_equal(baked[k], src[k]), f"{k}: baked model is not in the MatSpray model's Gaussian order"
q_o_conj = qnorm(np.stack([src[f"rot_{i}"] for i in range(4)], 1).astype(np.float64)) * np.array([1, -1, -1, -1])
nrm_b = np.stack([baked["nx"], baked["ny"], baked["nz"]], 1).astype(np.float64)

for d in sorted(glob.glob(f"{frames_dir}/frame_*/point_cloud.ply")):
    k = int(os.path.basename(os.path.dirname(d)).split("_")[1])
    f = PlyData.read(d)["vertex"].data
    q = np.stack([f[f"rot_{i}"] for i in range(4)], 1).astype(np.float64)
    Q = qmul(qnorm(q), q_o_conj)                   # pose rotation of each Gaussian
    w_, v_ = Q[:, :1], Q[:, 1:]
    t = 2 * np.cross(v_, nrm_b)
    nrm = nrm_b + w_ * t + np.cross(v_, t)
    data = baked.copy()
    for c in ("x", "y", "z", "rot_0", "rot_1", "rot_2", "rot_3"):
        data[c] = f[c]
    data["nx"], data["ny"], data["nz"] = nrm.T.astype(np.float32)
    PlyData([PlyElement.describe(data, "vertex")]).write(f"{out}/frame_{k:03d}.ply")
    print(f"frame {k:03d}", flush=True)
print(f"-> {out}")
