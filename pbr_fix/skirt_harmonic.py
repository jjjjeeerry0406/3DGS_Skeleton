"""Skirt / hem anti-tearing skin weights (numpy only; port target: gs_blend_export.py).
1. Test-pose the splats with LBS (stride / kick / split of the legs) and find kNN pairs that stretch > thr.
2. Free set = splats within R of a torn splat that are driven by leg/foot bones (iterated `rounds` times).
3. Solve screened Laplace on the kNN graph for the free splats' full weight vectors:
       (L_FF + keep*D) W_F = -L_FK W_K + keep*D W0_F      (conjugate gradient, Jacobi preconditioned)
   so the weights blend smoothly between the anchors (waist, legs, feet) instead of jumping L/R or thigh/hips."""
import numpy as np

TEST_POSES = {"stride": {"LeftUpLeg": ("x", -45), "RightUpLeg": ("x", 35), "LeftLeg": ("x", 25)},
              "kick": {"LeftUpLeg": ("x", -95), "LeftLeg": ("x", 40)},
              "split": {"LeftUpLeg": ("y", 35), "RightUpLeg": ("y", -35)}}
LEG_BONES = ("LeftUpLeg", "LeftLeg", "LeftFoot", "LeftToeBase", "RightUpLeg", "RightLeg", "RightFoot", "RightToeBase")

def _rot(axis, deg):
    t = np.radians(deg); c, s = np.cos(t), np.sin(t)
    return {"x": np.array([[1, 0, 0], [0, c, -s], [0, s, c]]), "y": np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]),
            "z": np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])}[axis]

def _lbs(X, idx, w, names, parents, heads, pose):
    G = []
    for b in range(len(names)):
        T = np.eye(4)
        if names[b] in pose:
            R = _rot(*pose[names[b]]); T[:3, :3] = R; T[:3, 3] = heads[b] - R @ heads[b]
        G.append(T if parents[b] < 0 else G[parents[b]] @ T)
    G = np.array(G); Ph = np.c_[X, np.ones(len(X))]; P = np.zeros_like(X)
    for k in range(idx.shape[1]):
        P += w[:, k:k + 1] * np.einsum("nij,nj->ni", G[idx[:, k]][:, :3, :], Ph)
    return P

def knn_grid(X, k=8, cell=None, chunk=4000):
    """Exact-ish kNN with a uniform grid (search 3x3x3 cells; cell >= typical k-th neighbour distance)."""
    n = len(X)
    if cell is None:
        ext = np.ptp(X, 0); cell = max(float(np.cbrt(np.prod(np.maximum(ext, 1e-3)) / n * (k + 1) * 2)), 1e-3)
    ci = np.floor((X - X.min(0)) / cell).astype(np.int64); dims = ci.max(0) + 3; ci += 1
    key = (ci[:, 0] * dims[1] + ci[:, 1]) * dims[2] + ci[:, 2]
    order = np.argsort(key, kind="stable"); ks = key[order]
    ukey, start, cnt = np.unique(ks, return_index=True, return_counts=True)
    M = int(cnt.max())
    offs = np.array([(a * dims[1] + b) * dims[2] + c for a in (-1, 0, 1) for b in (-1, 0, 1) for c in (-1, 0, 1)])
    nb = np.zeros((n, k), np.int64); nd = np.zeros((n, k))
    ar = np.arange(M)
    for s in range(0, n, chunk):
        q = np.arange(s, min(n, s + chunk))
        cand_keys = key[q][:, None] + offs[None, :]                     # (c,27)
        pos = np.searchsorted(ukey, cand_keys); pos = np.clip(pos, 0, len(ukey) - 1)
        hit = ukey[pos] == cand_keys
        st = np.where(hit, start[pos], 0); ct = np.where(hit, cnt[pos], 0)
        sl = st[:, :, None] + ar[None, None, :]                          # (c,27,M)
        valid = ar[None, None, :] < ct[:, :, None]
        cand = order[np.where(valid, sl, 0)].reshape(len(q), -1); valid = valid.reshape(len(q), -1)
        d2 = ((X[cand] - X[q][:, None, :]) ** 2).sum(-1)
        d2[~valid] = np.inf; d2[cand == q[:, None]] = np.inf
        kk = min(k, d2.shape[1] - 1)
        part = np.argpartition(d2, kk, 1)[:, :k]
        pd = np.take_along_axis(d2, part, 1); o = np.argsort(pd, 1)
        nb[q] = np.take_along_axis(cand, np.take_along_axis(part, o, 1), 1); nd[q] = np.sqrt(np.take_along_axis(pd, o, 1))
    nd[~np.isfinite(nd)] = cell * 2
    return nb, nd

def _ball_mask(nbr_lists_fn, X, seeds, R, cell):
    pass

def dilate(X, seed, R):
    """Mask of points within ~R of any seed point (grid: cell=R/2, Chebyshev 2 cells, then exact check)."""
    if not seed.any(): return seed.copy()
    cell = R / 2.0; lo = X.min(0)
    ci = np.floor((X - lo) / cell).astype(np.int64)
    dims = ci.max(0) + 5; ci += 2
    key = lambda c: (c[:, 0] * dims[1] + c[:, 1]) * dims[2] + c[:, 2]
    occ = np.unique(key(ci[seed]))
    out = np.zeros(len(X), bool)
    for a in range(-2, 3):
        for b in range(-2, 3):
            for c in range(-2, 3):
                out |= np.isin(key(ci + np.array([a, b, c])), occ)
    return out

def _cg(matvec, b, diag, iters=400, tol=1e-6):
    x = np.zeros_like(b); r = b - matvec(x); z = r / diag[:, None]; p = z.copy()
    rz = (r * z).sum(0); b2 = np.maximum((b * b).sum(0), 1e-20)
    for _ in range(iters):
        Ap = matvec(p); a = rz / np.maximum((p * Ap).sum(0), 1e-30)
        x += a * p; r -= a * Ap
        if np.all((r * r).sum(0) / b2 < tol * tol): break
        z = r / diag[:, None]; rz2 = (r * z).sum(0); p = z + (rz2 / np.maximum(rz, 1e-30)) * p; rz = rz2
    return x

def skirt_harmonic_weights(X, idx, w, names, parents, heads, R=0.06, thr=1.4, rounds=3, keep=0.02, k=8,
                           min_move=0.01, log=print):
    """X (n,3) rest positions (metres), idx/w (n,K) top-K skin weights, heads (B,3). Returns idx, w, info."""
    n, B = len(X), len(names); K = idx.shape[1]; bi = {nm: i for i, nm in enumerate(names)}
    if not all(b in bi for b in ("LeftUpLeg", "RightUpLeg", "LeftLeg", "RightLeg")):
        return idx, w, {"free": 0}
    pose_ok = {p: {b: v for b, v in d.items() if b in bi} for p, d in TEST_POSES.items()}
    legids = [bi[b] for b in LEG_BONES if b in bi]
    W0 = np.zeros((n, B)); np.add.at(W0, (np.repeat(np.arange(n), K), idx.ravel().astype(np.int64)), w.ravel())
    legw = W0[:, legids].sum(1)
    # work only in the region around leg-driven splats
    reg = dilate(X, legw > 0.02, 2 * R); ridx = np.where(reg)[0]; Xr = X[ridx]; m = len(ridx)
    nb, nd = knn_grid(Xr, k)
    i0 = np.repeat(np.arange(m), k); i1 = nb.ravel(); ew = 1 / np.maximum(nd.ravel(), 0.005)
    # symmetric graph Laplacian via edge lists (both directions)
    e0 = np.r_[i0, i1]; e1 = np.r_[i1, i0]; ee = np.r_[ew, ew]
    deg = np.bincount(e0, ee, m)
    d0 = np.maximum(nd.ravel(), 1e-4)
    Wr0 = W0[ridx]; W = Wr0.copy(); lw = legw[ridx]
    free = np.zeros(m, bool); torn_first = 0
    for rnd in range(rounds):
        cidx = np.argsort(-W, 1)[:, :K]; cw = np.take_along_axis(W, cidx, 1); cw /= np.maximum(cw.sum(1, keepdims=True), 1e-12)
        tear = np.zeros(m, bool)
        for p in pose_ok.values():
            P = _lbs(Xr, cidx, cw, names, parents, heads, p)
            d1 = np.linalg.norm(P[i0] - P[i1], axis=1); t = (d1 > thr * d0) & (d1 - d0 > min_move)
            tear[i0[t]] = True; tear[i1[t]] = True
        if rnd == 0: torn_first = int(tear.sum())
        free |= dilate(Xr, tear, R) & (lw > 0.02)
        F = np.where(free)[0]
        if len(F) == 0: break
        W = Wr0.copy()
        pos = -np.ones(m, np.int64); pos[F] = np.arange(len(F))
        isF = free[e0] & free[e1]; fK = free[e0] & ~free[e1]
        lk = keep * deg[F]
        cols = np.where(np.abs(Wr0).sum(0) > 0)[0]
        # rhs = -L_FK W_K + keep*D*W0_F ; L_FK = -A_FK  ->  +A_FK W_K
        rhs = np.zeros((len(F), len(cols)))
        np.add.at(rhs, pos[e0[fK]], ee[fK, None] * Wr0[e1[fK]][:, cols])
        rhs += lk[:, None] * Wr0[F][:, cols]
        a0, a1, aw = pos[e0[isF]], pos[e1[isF]], ee[isF]
        diag = deg[F] + lk
        def mv(V):
            out = diag[:, None] * V
            np.subtract.at(out, a0, aw[:, None] * V[a1]); return out
        sol = _cg(mv, rhs, diag)
        W[F] = 0; W[np.ix_(F, cols)] = np.clip(sol, 0, None)
    order = np.argsort(-W, 1)[:, :K]; nw = np.take_along_axis(W, order, 1); nw /= np.maximum(nw.sum(1, keepdims=True), 1e-12)
    idx2 = idx.copy(); w2 = w.copy()
    idx2[ridx] = order.astype(idx.dtype); w2[ridx] = nw.astype(w.dtype)
    info = {"skirt_region": int(m), "skirt_free": int(free.sum()), "skirt_torn_before": torn_first}
    log(f"skirt weights: {info}")
    return idx2, w2, info
