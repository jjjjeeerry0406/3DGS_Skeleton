"""Step 4: pose the full MatSpray PBR model for every animation frame (materials untouched).

~/MatSpray/venv/bin/python pose_frames.py <MatSpray point_cloud.ply> <work dir> <out dir> [skirt sigma]
skirt sigma (fraction of model height, e.g. 0.08; default 0 = off): smooth the skinning weights of every
Gaussian that follows the legs with a Gaussian kernel of that width, so a long robe between the legs stretches
like a skirt instead of tearing into streaks; feet / toes keep their own weights.
work dir: align.npy (step 1), mia_state.npz (step 2), frames.npz (step 3).
Chain per Gaussian: original --align--> aligned --G--> MIA normalised --rest LBS--> T-pose --C--> Blender world
--frame skinning--> posed world --(C G align)^-1--> original coordinates (so MatSpray cameras / env up still apply).
Positions, rotations and normals are moved; scales, opacity, SH and all PBR fields stay as they are.
Output: <out>/frame_NNN/point_cloud.ply + mlp_data -> <out>/mlp_data_ref (MatSpray's mlp_data plus
material_xyz.npy = rest positions, so the material networks keep using the unposed positions).
"""
import os
import sys

import numpy as np
from plyfile import PlyData, PlyElement

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from quat import fit_similarity, mat2quat, polar_rot, qmul, qnorm  # noqa: E402

src, work, out = sys.argv[1:4]
skirt = float(sys.argv[4]) if len(sys.argv) > 4 else 0.0
os.makedirs(out, exist_ok=True)
ply = PlyData.read(src)["vertex"].data
st = np.load(f"{work}/mia_state.npz")
fr = np.load(f"{work}/frames.npz")
A = np.load(f"{work}/align.npy")
n = len(ply)
assert len(st["gs_in"]) == n == len(fr["rest"]), (n, len(st["gs_in"]), len(fr["rest"]))

xyz_o = np.stack([ply["x"], ply["y"], ply["z"]], 1).astype(np.float64)
q_o = qnorm(np.stack([ply[f"rot_{i}"] for i in range(4)], 1).astype(np.float64))
nrm_o = np.stack([ply["nx"], ply["ny"], ply["nz"]], 1).astype(np.float64)

G, rg = fit_similarity(st["gs_in"][:, :3].astype(np.float64), st["gs_norm"][:, :3].astype(np.float64))
C, rc = fit_similarity(st["gs_rest"][:, :3].astype(np.float64), fr["rest"].astype(np.float64))
span = np.ptp(fr["rest"], 0).max()
print(f"fit aligned->normalised rms {rg:.2e}, T-pose->Blender rms {rc / span:.2e} of model size")
if rc / span > 1e-3:
    raise SystemExit("T-pose Gaussians do not match the Blender mesh vertices (order or count changed)")
fwd = C @ G @ A                      # original -> Blender world (global similarity, without the per-Gaussian pose)
Post = np.linalg.inv(fwd)
R_post = polar_rot(Post[:3, :3])
R_C = polar_rot(C[:3, :3])
q_rest_w = qmul(np.broadcast_to(mat2quat(R_C), (n, 4)), qnorm(st["gs_rest"][:, 7:11].astype(np.float64)))
rest_w = fr["rest"].astype(np.float64)

ref = f"{out}/mlp_data_ref"
mlp = os.path.join(os.path.dirname(os.path.abspath(src)), "mlp_data")
os.makedirs(ref, exist_ok=True)
for f in os.listdir(mlp):
    if f != "material_xyz.npy" and not os.path.lexists(f"{ref}/{f}"):
        os.symlink(os.path.join(mlp, f), f"{ref}/{f}")
np.save(f"{ref}/material_xyz.npy", xyz_o.astype(np.float32))
meta = src.replace(".ply", "_metadata.json")

W, D = fr["W"].astype(np.float64), fr["D"].astype(np.float64)
if skirt > 0:
    from scipy.spatial import cKDTree
    names = [str(b).split(":")[-1] for b in fr["bones"]]
    legs = [i for i, b in enumerate(names) if "Leg" in b or "Foot" in b or "Toe" in b]
    feet = [i for i, b in enumerate(names) if "Foot" in b or "Toe" in b]
    sel = np.where(W[:, legs].sum(1) > 0.02)[0]
    sig = skirt * span
    rng = np.random.default_rng(0)
    sub = rng.choice(n, min(n, 40000), replace=False)
    tree = cKDTree(rest_w[sub])
    Ws = W.copy()
    for _ in range(2):                                   # two passes of kernel smoothing on a 40k subsample
        dist, idx = tree.query(rest_w[sel], k=96, distance_upper_bound=3 * sig)
        g = np.where(np.isfinite(dist), np.exp(-0.5 * (dist / sig) ** 2), 0.0)
        Wn = np.einsum("nk,nkb->nb", g, Ws[sub][np.minimum(idx, len(sub) - 1)]) / np.maximum(g.sum(1, keepdims=True), 1e-12)
        Ws[sel] = Wn
    keep = np.clip(W[sel][:, feet].sum(1, keepdims=True), 0, 1)   # feet keep their own weights
    W[sel] = keep * W[sel] + (1 - keep) * Ws[sel]
    W /= W.sum(1, keepdims=True)
    print(f"skirt smoothing: {len(sel)} Gaussians, sigma {sig:.3f} ({skirt} of height)")
for k, f in enumerate(fr["frames"]):
    M = np.einsum("nb,bij->nij", W, D[k])
    p_w = np.einsum("nij,nj->ni", M[:, :3, :3], rest_w) + M[:, :3, 3]
    q_w = qmul(mat2quat(polar_rot(M[:, :3, :3])), q_rest_w)
    p = p_w @ Post[:3, :3].T + Post[:3, 3]
    q = qnorm(qmul(np.broadcast_to(mat2quat(R_post), (n, 4)), q_w))
    Q = qmul(q, q_o * np.array([1, -1, -1, -1]))         # total rotation of each Gaussian: original -> this frame
    w_, v_ = Q[:, :1], Q[:, 1:]
    t = 2 * np.cross(v_, nrm_o)
    nrm = nrm_o + w_ * t + np.cross(v_, t)
    data = ply.copy()
    data["x"], data["y"], data["z"] = p.T.astype(np.float32)
    for i in range(4):
        data[f"rot_{i}"] = q[:, i].astype(np.float32)
    data["nx"], data["ny"], data["nz"] = nrm.T.astype(np.float32)
    d = f"{out}/frame_{k:03d}"
    os.makedirs(d, exist_ok=True)
    PlyData([PlyElement.describe(data, "vertex")]).write(f"{d}/point_cloud.ply")
    if os.path.exists(meta):
        os.system(f"cp '{meta}' '{d}/point_cloud_metadata.json'")
    if not os.path.lexists(f"{d}/mlp_data"):
        os.symlink(os.path.abspath(ref), f"{d}/mlp_data")
    move = np.linalg.norm(p - xyz_o, axis=1)
    print(f"frame {k} (anim {f}): moved median {np.median(move):.3f}, p99 {np.percentile(move, 99):.3f}", flush=True)
print(f"{len(fr['frames'])} frames -> {out}")
