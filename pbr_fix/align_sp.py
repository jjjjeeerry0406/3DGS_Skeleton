"""Align SH export (skin rest X) to PBR export (skin rest X) via bone heads (Umeyama similarity) + ICP.
Usage: align_sp.py <sh_export_dir> <pbr_export_dir> <out.npz>"""
import sys, numpy as np
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from analyze_weights import read_skin
from scipy.spatial import cKDTree
from plyio import read_ply
def umeyama(A, B):
    ma, mb = A.mean(0), B.mean(0); a, b = A - ma, B - mb
    U, S, Vt = np.linalg.svd(b.T @ a / len(A)); D = np.eye(3); D[2, 2] = np.sign(np.linalg.det(U @ Vt))
    R = U @ D @ Vt; s = np.trace(np.diag(S) @ D) / (a ** 2).sum(1).mean(); return s, R, mb - s * R @ ma
def load(m):
    e = m  # export dir written by gs_blend_export.py (gs_skin.bin + gs_rest.ply)
    names, par, heads, X, idx, w = read_skin(e + "/gs_skin.bin"); p, A = read_ply(e + "/gs_rest.ply")
    return names, np.asarray(heads, float), X.astype(float), 1 / (1 + np.exp(-A[:, p.index("opacity")]))
if __name__ == "__main__":
    a, b = sys.argv[1:3]
    na, ha, Xa, oa = load(a); nb_, hb, Xb, ob = load(b)
    com = [n for n in na if n in nb_]
    s, R, t = umeyama(ha[[na.index(n) for n in com]], hb[[nb_.index(n) for n in com]])
    res = np.linalg.norm((ha[[na.index(n) for n in com]] @ R.T) * s + t - hb[[nb_.index(n) for n in com]], axis=1)
    print("bones", len(com), "scale %.4f" % s, "head residual median %.3f max %.3f (%s)" % (np.median(res), res.max(), com[res.argmax()]))
    Y = Xb[ob > 0.5]; tr = cKDTree(Y)
    P = Xa @ R.T * s + t
    d, _ = tr.query(P[oa > 0.5]); print("after heads: nn median %.4f p90 %.4f" % (np.median(d), np.percentile(d, 90)))
    for it in range(15):
        Q = Xa[oa > 0.5] @ R.T * s + t; d, j = tr.query(Q); keep = d < np.percentile(d, 80)
        s, R, t = umeyama(Xa[oa > 0.5][keep], Y[j[keep]])
    d, _ = tr.query(Xa[oa > 0.5] @ R.T * s + t); print("after ICP: nn median %.4f p90 %.4f" % (np.median(d), np.percentile(d, 90)))
    np.savez(sys.argv[3], s=s, R=R, t=t)
