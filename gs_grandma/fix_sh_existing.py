"""2026-12-16: rotate SH bands 1-3 of an already carved person ply (old carve_gs.py left f_rest in the COLMAP frame).
Rows are matched to the scene ply by their unchanged columns (f_dc, opacity, f_rest), the carve similarity is fitted
from the positions, and f_rest is rotated with it. Positions / everything else stay byte-identical.
usage: fix_sh_existing.py <carved.ply> <scene.ply> <out.ply>"""
import sys, os, numpy as np
from plyfile import PlyData, PlyElement
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shrot import rotate_f_rest
cp, sp, op = sys.argv[1:4]
C = PlyData.read(cp)["vertex"].data; S = PlyData.read(sp)["vertex"].data
keys = ["f_dc_0", "f_dc_1", "f_dc_2", "opacity"] + [f"f_rest_{i}" for i in range(45)]
def sig(A): return np.ascontiguousarray(np.stack([A[k] for k in keys], 1).astype(np.float32)).view(np.dtype((np.void, 4 * len(keys)))).ravel()
cs, ss = sig(C), sig(S)
order = np.argsort(ss); pos = np.searchsorted(ss[order], cs); pos = np.clip(pos, 0, len(ss) - 1)
idx = order[pos]; ok = ss[idx] == cs
print(f"matched {ok.sum()} / {len(C)}")
assert ok.mean() > 0.999
X = np.stack([S["x"], S["y"], S["z"]], 1)[idx[ok]].astype(np.float64); Y = np.stack([C["x"], C["y"], C["z"]], 1)[ok].astype(np.float64)
mx, my = X.mean(0), Y.mean(0); U, s_, Vt = np.linalg.svd((Y - my).T @ (X - mx)); D = np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))])
R = U @ D @ Vt; sc = (s_ * np.diag(D)).sum() / ((X - mx) ** 2).sum(); t = my - sc * R @ mx
err = np.linalg.norm(sc * X @ R.T + t - Y, axis=1)
print(f"carve rotation {np.degrees(np.arccos(np.clip((np.trace(R) - 1) / 2, -1, 1))):.1f} deg, scale {sc:.4f}, fit err max {err.max():.2e}")
assert err.max() < 1e-3
F = rotate_f_rest(np.stack([C[f"f_rest_{i}"] for i in range(45)], 1).astype(np.float64), R)
out = C.copy()
for i in range(45): out[f"f_rest_{i}"] = F[:, i]
PlyData([PlyElement.describe(out, "vertex")]).write(op); print("wrote", op)
