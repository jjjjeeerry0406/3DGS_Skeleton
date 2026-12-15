"""Map a skeleton file's splats (gs_blend_export gs_rest.ply, captured pose) back into the COLMAP/MatSpray
frame of the 3DGS they came from (same splat order), so both render with the same cameras.
usage: align_skel.py <gs_rest.ply> <reference.ply (same order)> <out.ply>"""
import sys, json
import numpy as np
from plyfile import PlyData, PlyElement
rest_p, ref_p, out_p = sys.argv[1:4]
R = PlyData.read(rest_p).elements[0].data
B = PlyData.read(ref_p).elements[0].data
assert len(R) == len(B), (len(R), len(B))
X = np.stack([R["x"], R["y"], R["z"]], 1).astype(np.float64)
Y = np.stack([B["x"], B["y"], B["z"]], 1).astype(np.float64)
mx, my = X.mean(0), Y.mean(0)
U, S, Vt = np.linalg.svd((Y - my).T @ (X - mx))
D = np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))])
Rot = U @ D @ Vt
s = (S * np.diag(D)).sum() / ((X - mx) ** 2).sum()
t = my - s * Rot @ mx
P = s * X @ Rot.T + t
err = np.linalg.norm(P - Y, axis=1)
ext = np.linalg.norm(Y.max(0) - Y.min(0))
# quaternion of Rot (w,x,y,z)
def mat2q(m):
    w = np.sqrt(max(0, 1 + m[0, 0] + m[1, 1] + m[2, 2])) / 2
    x = np.copysign(np.sqrt(max(0, 1 + m[0, 0] - m[1, 1] - m[2, 2])) / 2, m[2, 1] - m[1, 2])
    y = np.copysign(np.sqrt(max(0, 1 - m[0, 0] + m[1, 1] - m[2, 2])) / 2, m[0, 2] - m[2, 0])
    z = np.copysign(np.sqrt(max(0, 1 - m[0, 0] - m[1, 1] + m[2, 2])) / 2, m[1, 0] - m[0, 1])
    return np.array([w, x, y, z])
a = mat2q(Rot)
b = np.stack([R["rot_%d" % i] for i in range(4)], 1).astype(np.float64)
b /= np.linalg.norm(b, axis=1, keepdims=True)
q = np.stack([a[0]*b[:,0]-a[1]*b[:,1]-a[2]*b[:,2]-a[3]*b[:,3], a[0]*b[:,1]+a[1]*b[:,0]+a[2]*b[:,3]-a[3]*b[:,2],
              a[0]*b[:,2]-a[1]*b[:,3]+a[2]*b[:,0]+a[3]*b[:,1], a[0]*b[:,3]+a[1]*b[:,2]-a[2]*b[:,1]+a[3]*b[:,0]], 1)
# rotation difference vs reference (orientation agreement of splats)
c = np.stack([B["rot_%d" % i] for i in range(4)], 1).astype(np.float64); c /= np.linalg.norm(c, axis=1, keepdims=True)
ang = np.degrees(2 * np.arccos(np.clip(np.abs((q * c).sum(1)), 0, 1)))
out = np.zeros(len(B), dtype=[(n, "f4") for n in R.dtype.names if n not in ("nx", "ny", "nz")])
for n in out.dtype.names:
    out[n] = R[n]
out["x"], out["y"], out["z"] = P[:, 0], P[:, 1], P[:, 2]
for i in range(4):
    out["rot_%d" % i] = q[:, i]
for i in range(3):
    out["scale_%d" % i] = R["scale_%d" % i] + np.log(s)
PlyData([PlyElement.describe(out, "vertex")]).write(out_p)
ds = np.abs(np.stack([out["scale_%d" % i] - B["scale_%d" % i] for i in range(3)], 1)).max(1)
dc = np.abs(np.stack([R["f_dc_%d" % i] - B["f_dc_%d" % i] for i in range(3)], 1)).max(1)
nrest = sum(n.startswith("f_rest_") for n in R.dtype.names)
rep = {"n": int(len(B)), "scale": float(s), "pos_err_rel_mean": float(err.mean() / ext), "pos_err_rel_max": float(err.max() / ext),
       "rot_diff_deg_median": float(np.median(ang)), "rot_diff_deg_p99": float(np.percentile(ang, 99)),
       "logscale_diff_max": float(ds.max()), "f_dc_diff_max": float(dc.max()), "f_rest_count": int(nrest)}
print(json.dumps(rep))
json.dump(rep, open(out_p[:-4] + "_align.json", "w"), indent=1)
