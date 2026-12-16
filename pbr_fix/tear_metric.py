"""Tearing metric: rest kNN pairs in the lower body, fraction stretched > 1.6x (and > 2 cm) after posing.
Usage: tear_metric.py <export> [w.npz ...]"""
import sys, numpy as np
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from analyze_weights import read_skin
from scipy.spatial import cKDTree
POSES = {"stride": {"LeftUpLeg": ("x", -45), "RightUpLeg": ("x", 35), "LeftLeg": ("x", 25)},
         "kick": {"LeftUpLeg": ("x", -95), "LeftLeg": ("x", 40)},
         "split": {"LeftUpLeg": ("y", 35), "RightUpLeg": ("y", -35)}}
def rot(axis, deg):
    t = np.radians(deg); c, s = np.cos(t), np.sin(t)
    return {"x": np.array([[1, 0, 0], [0, c, -s], [0, s, c]]), "y": np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])}[axis]
def lbs(X, idx, w, names, par, heads, pose):
    G = []
    for b in range(len(names)):
        T = np.eye(4)
        if names[b] in POSES[pose]:
            R = rot(*POSES[pose][names[b]]); T[:3, :3] = R; T[:3, 3] = heads[b] - R @ heads[b]
        G.append(T if par[b] < 0 else G[par[b]] @ T)
    G = np.array(G); Ph = np.c_[X, np.ones(len(X))]; P = np.zeros_like(X)
    for k in range(idx.shape[1]):
        P += w[:, k:k+1] * np.einsum("nij,nj->ni", G[idx[:, k]][:, :3, :], Ph)
    return P
exp = sys.argv[1]
names, par, heads, X, idx0, w0 = read_skin(exp + "/gs_skin.bin"); X = X.astype(np.float64)
bi = {n: i for i, n in enumerate(names)}
hz = heads[bi["Hips"]]
# lower body region: below hips + 5 cm (Z up in skin space? find vertical axis via head-foot)
up = heads[bi["Head"]] - heads[bi["LeftFoot"]]; up /= np.linalg.norm(up)
sel = np.where(((X - hz) @ up) < 0.05)[0]
tr = cKDTree(X[sel]); d, nb = tr.query(X[sel], 7); i0 = np.repeat(sel, 6); i1 = sel[nb[:, 1:].ravel()]
d0 = np.linalg.norm(X[i0] - X[i1], axis=1); ok = d0 > 1e-4; i0, i1, d0 = i0[ok], i1[ok], d0[ok]
for wf in ["orig"] + sys.argv[2:]:
    if wf == "orig": idx, w = idx0, w0.astype(np.float64)
    else: z = np.load(wf); idx, w = z["idx"], z["w"].astype(np.float64)
    out = []
    for p in POSES:
        P = lbs(X, idx, w, names, par, heads, p)
        d1 = np.linalg.norm(P[i0] - P[i1], axis=1)
        out.append("%s %.2f%%" % (p, 100 * np.mean((d1 > 1.6 * d0) & (d1 - d0 > 0.02))))
    print("%-28s" % wf.split("/")[-1], "  ".join(out))
