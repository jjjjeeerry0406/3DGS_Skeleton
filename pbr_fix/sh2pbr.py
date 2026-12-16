"""Build a hybrid PBR ply on the clean SH model: geometry / opacity / SH colour from the SH 3DGS, materials
(albedo, roughness, metallic) transferred from the MatSpray PBR model, normals from the SH splat geometry
(shortest axis, oriented away from the nearest bone, neighbour-smoothed).
Usage: sh2pbr.py <sh_export_dir> <pbr_export_dir> <sh_source.ply> <out.ply> [--smooth K] [--mix a]
Writes the SH source ply's columns (same splat order -> gs_blend_export picks it up as the source) + PBR fields."""
import sys, argparse, numpy as np
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from analyze_weights import read_skin
from scipy.spatial import cKDTree
from plyio import read_ply, write_ply
from align_sp import umeyama
ap = argparse.ArgumentParser()
ap.add_argument("sh_exp"); ap.add_argument("pbr_exp"); ap.add_argument("sh_src"); ap.add_argument("out")
ap.add_argument("--smooth", type=int, default=12); ap.add_argument("--iters", type=int, default=2)
a = ap.parse_args()
sig = lambda o: 1 / (1 + np.exp(-np.clip(o, -60, 60)))
# --- SH model: source ply (captured pose, own frame) and its export (Blender world, metres)
ps, S = read_ply(a.sh_src); n = len(S); g = lambda k: S[:, ps.index(k)].astype(np.float64)
names, par, heads, Xs, idx_s, w_s = read_skin(a.sh_exp + "/gs_skin.bin"); Xs = Xs.astype(np.float64)
assert len(Xs) == n, (len(Xs), n)
src = np.c_[g("x"), g("y"), g("z")]
Aff = np.linalg.lstsq(np.c_[src, np.ones(n)], Xs, rcond=None)[0]           # src -> world (4x3)
fit = np.abs(np.c_[src, np.ones(n)] @ Aff - Xs).max(); print("SH src->world fit max %.2e m" % fit)
M = Aff[:3].T                                                            # linear part (world = M src + t)
op_s = sig(g("opacity"))
# --- PBR model export (world of its own rig)
namesP, parP, headsP, Xp, _, _ = read_skin(a.pbr_exp + "/gs_skin.bin"); Xp = Xp.astype(np.float64)
pp, P = read_ply(a.pbr_exp + "/gs_rest.ply"); gp = lambda k: P[:, pp.index(k)].astype(np.float64)
op_p = sig(gp("opacity"))
# align SH world -> PBR world: bone heads (similarity) then ICP on opaque splats
com = [k for k in names if k in namesP]
sc, R, t = umeyama(np.asarray(heads, float)[[names.index(k) for k in com]], np.asarray(headsP, float)[[namesP.index(k) for k in com]])
Y = Xp[op_p > 0.3]; tr = cKDTree(Y); vis = op_s > 0.3
for it in range(20):
    Q = Xs[vis] @ R.T * sc + t; d, j = tr.query(Q); keep = d < np.percentile(d, 80)
    sc, R, t = umeyama(Xs[vis][keep], Y[j[keep]])
Q = Xs @ R.T * sc + t; d, _ = tr.query(Q[vis]); print("SH->PBR align: nn median %.4f p90 %.4f m" % (np.median(d), np.percentile(d, 90)))
# --- material transfer: opacity- and distance-weighted mean of the 8 nearest opaque PBR splats
sel = np.where(op_p > 0.3)[0]; tr = cKDTree(Xp[sel]); d, j = tr.query(Q, 8); j = sel[j]
wt = op_p[j] / np.maximum(d, 0.003) ** 2; wt /= wt.sum(1, keepdims=True)
mat = {k: (wt * gp(k)[j]).sum(1) for k in ("albedo_r", "albedo_g", "albedo_b", "roughness", "metallic")}
# --- normals from SH geometry (world space): shortest axis
qv = np.c_[g("rot_0"), g("rot_1"), g("rot_2"), g("rot_3")]; qv /= np.linalg.norm(qv, axis=1, keepdims=True)
qw, qx, qy, qz = qv.T
Rq = np.stack([np.stack([1-2*(qy*qy+qz*qz), 2*(qx*qy-qw*qz), 2*(qx*qz+qw*qy)], -1),
               np.stack([2*(qx*qy+qw*qz), 1-2*(qx*qx+qz*qz), 2*(qy*qz-qw*qx)], -1),
               np.stack([2*(qx*qz-qw*qy), 2*(qy*qz+qw*qx), 1-2*(qx*qx+qy*qy)], -1)], 1)
sc3 = np.exp(np.c_[g("scale_0"), g("scale_1"), g("scale_2")])
# covariance in world: M R S^2 R^T M^T -> smallest eigenvector = normal (handles the affine correctly)
C = np.einsum("ij,njk->nik", M, Rq * sc3[:, None, :] ** 1)               # M R S
C = C @ np.transpose(C, (0, 2, 1))
ev, evec = np.linalg.eigh(C); N = evec[:, :, 0]; flat = np.sqrt(ev[:, 0] / np.maximum(ev[:, 1], 1e-20))
# outward from the nearest bone segment
H = np.asarray(heads, float); best = np.full(n, np.inf); out = np.zeros((n, 3))
for b in range(len(names)):
    if par[b] < 0: continue
    p0, p1 = H[par[b]], H[b]; dd = p1 - p0; tt = np.clip(((Xs - p0) @ dd) / max(dd @ dd, 1e-12), 0, 1)
    r = Xs - (p0 + tt[:, None] * dd); dist = np.linalg.norm(r, axis=1); m = dist < best
    best[m] = dist[m]; out[m] = r[m] / np.maximum(dist[m, None], 1e-9)
N *= np.sign(np.sum(N * out, 1, keepdims=True) + 1e-12)
# smooth: neighbours weighted by opacity * flatness confidence, sign-aligned, then re-orient outward
trs = cKDTree(Xs); dk, jk = trs.query(Xs, a.smooth + 1)
conf = op_s * np.clip(1 - flat, 0.05, 1)
for _ in range(a.iters):
    Nn = N[jk]; sgn = np.sign(np.einsum("nkj,nj->nk", Nn, N)); sgn[sgn == 0] = 1
    Nm = (Nn * (sgn * conf[jk])[:, :, None]).sum(1); Nm /= np.maximum(np.linalg.norm(Nm, axis=1, keepdims=True), 1e-12)
    N = Nm * np.sign(np.sum(Nm * out, 1, keepdims=True) + 1e-12)
print("normals: inward vs bone %.1f%%, neighbour angle median %.1f deg" % (
    100 * np.mean(np.sum(N * out, 1) < 0), np.degrees(np.arccos(np.clip(np.median(np.abs(np.einsum("nj,nkj->nk", N, N[jk[:, 1:]]))), -1, 1)))))
# normals back to the SH source frame (exporter rotates source normals with the source->world fit)
U, _, Vt = np.linalg.svd(M); Rsw = U @ Vt; Nsrc = N @ Rsw                 # world = Rsw src  ->  src = Rsw^T world
props = list(ps); A = S.copy()
for k in ("nx", "ny", "nz"):
    if k not in props: props.insert(3, k)
cols = {k: (S[:, ps.index(k)] if k in ps else None) for k in props}
cols["nx"], cols["ny"], cols["nz"] = Nsrc[:, 0], Nsrc[:, 1], Nsrc[:, 2]
for k, v in mat.items(): props.append(k); cols[k] = v
write_ply(a.out, props, np.stack([cols[k] for k in props], 1))
print("wrote", a.out, n, "splats; albedo mean", np.round([mat["albedo_r"].mean(), mat["albedo_g"].mean(), mat["albedo_b"].mean()], 3),
      "rough %.2f metal %.2f" % (mat["roughness"].mean(), mat["metallic"].mean()))
