"""2026-12-17: why do shoulder / clavicle / elbow / hip still protrude after the joint clamp, and do weight fixes help?
Analysis: for every newly protruding splat (clamp export, all-joint test of joint_all.py) record
  - centre outside the body capsules (= LBS 'webbing': the centre lands between two bones) or only the long-axis end
  - weight on bones that are not adjacent (dominant bone, its parent, its children) to the dominant bone
Variants (same splats, only weights / blending change):
  base   production weights (MIA vertex groups) + joint clamp
  adj    zero weights on bones not adjacent to the dominant bone, renormalise
  sharp  w^3 renormalised (narrower blend zone)
  adjsh  adj + sharp
  dqs    production weights, dual-quaternion blending instead of linear
Side effect: tearing = rest neighbour pairs (k=6, both opaque, < 3 cm apart) pulled > 3 cm further apart."""
import json, sys
sys.argv = sys.argv[:1]
from joint_all import *
import torch


def adjacent_only(m):
    par = m["par"]; I, W = m["I"], m["W"].copy(); dom = I[np.arange(len(I)), W.argmax(1)]
    ch = {b: {i for i, p in enumerate(par) if p == b} for b in range(len(par))}
    ok = np.zeros_like(W, bool)
    for k in range(4):
        b = I[:, k]
        ok[:, k] = (b == dom) | (b == par[dom]) | np.array([bb in ch[d] for bb, d in zip(b, dom)])
    W = np.where(ok, W, 0); W /= W.sum(1, keepdims=True); return W


def sharpen(W, p=3):
    W = W ** p; return W / W.sum(1, keepdims=True)


def mat2dq(G):
    q = m2q(G[:, :3, :3]); t = G[:, :3, 3]
    tq = np.c_[np.zeros(len(t)), t]
    def qm(a, b):
        w1, x1, y1, z1 = a.T; w2, x2, y2, z2 = b.T
        return np.stack([w1*w2-x1*x2-y1*y2-z1*z2, w1*x2+x1*w2+y1*z2-z1*y2, w1*y2-x1*z2+y1*w2+z1*x2, w1*z2+x1*y2-y1*x2+z1*w2], 1)
    return q, 0.5 * qm(tq, q), qm


def deform_dqs(m, G, W):
    I = m["I"]; qr, qd, qm = mat2dq(G)
    dom = I[np.arange(len(I)), W.argmax(1)]
    br = np.zeros((len(I), 4)); bd = np.zeros((len(I), 4))
    for k in range(4):
        r = qr[I[:, k]]; d = qd[I[:, k]]; s = np.sign((r * qr[dom]).sum(1)); s[s == 0] = 1
        br += (W[:, k] * s)[:, None] * r; bd += (W[:, k] * s)[:, None] * d
    nrm = np.linalg.norm(br, axis=1, keepdims=True); br /= nrm; bd /= nrm
    R = q2m(br); conj = br * np.array([1, -1, -1, -1]); t = 2 * qm(bd, conj)[:, 1:]
    Xp = np.einsum("nij,nj->ni", R, m["X"]) + t
    return Xp, R @ m["cov"] @ np.transpose(R, (0, 2, 1))


def deform_w(m, G, W):
    M = np.einsum("nk,nkij->nij", W, G[m["I"]])
    A = M[:, :3, :3]; return np.einsum("nij,nj->ni", A, m["X"]) + M[:, :3, 3], A @ m["cov"] @ np.transpose(A, (0, 2, 1))


def neighbour_pairs(X, ok, k=6, rmax=0.03):
    P = torch.tensor(X[ok]); idx = np.where(ok)[0]; out = []
    for s in range(0, len(P), 2048):
        d = torch.cdist(P[s:s + 2048], P); d[torch.arange(d.shape[0]), torch.arange(s, s + d.shape[0])] = 1e9
        v, j = d.topk(k, largest=False)
        for c in range(k):
            keep = (v[:, c] < rmax).numpy(); a = np.arange(s, s + d.shape[0])[keep]; out.append(np.stack([idx[a], idx[j[:, c].numpy()[keep]]], 1))
    return np.concatenate(out)


if __name__ == "__main__":
    m = load(SRC["clamp"]); nm, par = m["names"], m["par"]; segs = segments(m); I, W0 = m["I"], m["W"]
    G0 = np.tile(np.eye(4), (len(nm), 1, 1)); rest = prot(segs, G0, m["X"], m["cov"]) > 0.02
    pairs = neighbour_pairs(m["X"], m["op"] > 0.3); d0 = np.linalg.norm(m["X"][pairs[:, 0]] - m["X"][pairs[:, 1]], axis=1)
    Wadj = adjacent_only(m)
    VAR = {"base": (W0, "lbs"), "adj": (Wadj, "lbs"), "sharp": (sharpen(W0), "lbs"), "adjsh": (sharpen(Wadj), "lbs"), "dqs": (W0, "dqs")}
    dom = I[np.arange(len(I)), W0.argmax(1)]
    nonadj = 1 - Wadj.sum(1) * 0  # placeholder
    wna = W0.sum(1) - np.where(adjacent_only(m) > 0, W0, 0).sum(1)   # weight on non-adjacent bones
    res = {v: {} for v in VAR}; anal = {}
    for b, tag, G, sub in tests(m):
        grp = list(sub) + [par[b]]; w = sum(np.where(I == g, W0, 0).sum(1) for g in grp)
        sel = (m["op"] > 0.3) & (w >= 0.5) & (np.linalg.norm(m["X"] - m["heads"][b], axis=1) < 0.25)
        near = (np.linalg.norm(m["X"][pairs[:, 0]] - m["heads"][b], axis=1) < 0.25)
        for v, (Wv, how) in VAR.items():
            Xp, covp = deform_dqs(m, G, Wv) if how == "dqs" else deform_w(m, G, Wv)
            o = prot(segs, G, Xp, covp); fl = sel & (o > 0.02) & ~rest
            tear = near & (np.linalg.norm(Xp[pairs[:, 0]] - Xp[pairs[:, 1]], axis=1) - d0 > 0.03)
            r = res[v].setdefault(nm[b], dict(new=0, tear=0)); r["new"] += int(fl.sum()); r["tear"] += int(tear.sum())
            if v == "base" and fl.any():
                c_out = outside(segs, G, Xp) > 0.0
                a = anal.setdefault(nm[b], dict(n=0, centre_out=0, nonadj_w=0, mixed=0))
                a["n"] += int(fl.sum()); a["centre_out"] += int((fl & c_out).sum())
                a["nonadj_w"] += int((fl & (wna > 0.1)).sum())
                a["mixed"] += int((fl & (W0.max(1) < 0.7)).sum())
    json.dump(dict(res=res, anal=anal), open(f"{OUT}/joint_fix.json", "w"), ensure_ascii=False, indent=1)
    print("joint      " + "  ".join(f"{v:>13s}" for v in VAR))
    tot = {v: [0, 0] for v in VAR}
    for n in nm[1:]:
        print(f"{CN[n]:6s} " + "  ".join(f"{res[v][n]['new']:5d}/{res[v][n]['tear']:6d}" for v in VAR))
        for v in VAR: tot[v][0] += res[v][n]["new"]; tot[v][1] += res[v][n]["tear"]
    print("total  " + "  ".join(f"{a:5d}/{b:6d}" for a, b in tot.values()))
    print("analysis (base): n / centre outside / >10% weight on non-adjacent bones / max weight < 0.7")
    for n, a in anal.items(): print(f"{CN[n]:6s} {a['n']:3d} {a['centre_out']:3d} {a['nonadj_w']:3d} {a['mixed']:3d}")
