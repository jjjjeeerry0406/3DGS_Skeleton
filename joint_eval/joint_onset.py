"""2026-12-18: at which bend angle does each joint start to push splats out of the body?
ashin SH; every joint, the 4 directions of joint_all.py, angle 0..AMAX step 5 deg.  Modes:
  noclamp  : LBS, no joint clamp
  clamp    : production export (joint clamp)
  fade_v2  : clamp + Unreal test v2 (limb-clean weights, foreign-only spread 2.5 cm, hard cut)
Count = new protruding splats: 2-sigma end > 2 cm outside the body capsules AND at least 1 cm further out than at rest
(splats sitting just under 2 cm at rest otherwise 'protrude' at 5 deg); splats hidden by the fade not counted.
Onset = smallest angle where the worst direction reaches >= 1 / >= 5 / >= 10 new protruding splats."""
import json, sys
sys.argv = sys.argv[:1]
from joint_all import *

AMAX = {"Spine": 90, "Spine1": 90, "Spine2": 90, "Neck": 90, "Head": 90, "LeftShoulder": 60, "RightShoulder": 60,
        "LeftToeBase": 90, "RightToeBase": 90}
ANG = list(range(0, 155, 5))


def prepare(m):
    nm, par = m["names"], m["par"]; I, W = m["I"], m["W"]; n = len(I)
    part = np.array([1 if ("Arm" in x or "Hand" in x) else 2 if ("Leg" in x or "Foot" in x or "Toe" in x) else 0 for x in nm])
    dom = I[np.arange(n), W.argmax(1)]
    Wc = W.copy(); cross = (part[I] != part[dom][:, None]) & (part[I] != 0) & (part[dom][:, None] != 0)
    Wc[cross] = 0; Wc /= Wc.sum(1, keepdims=True)
    domc = I[np.arange(n), Wc.argmax(1)]; ch = {b: {i for i, p in enumerate(par) if p == b} for b in range(len(nm))}
    adj = np.zeros_like(Wc, bool)
    for k in range(4):
        b = I[:, k]; adj[:, k] = (b == domc) | (b == par[domc]) | np.array([bb in ch[d] for bb, d in zip(b, domc)])
    return Wc, adj


def run(m, mode):
    nm, par = m["names"], m["par"]; segs = segments(m); I, W0 = m["I"], m["W"]
    G0 = np.tile(np.eye(4), (len(nm), 1, 1)); o_rest = prot(segs, G0, m["X"], m["cov"]); rest = o_rest > 0.02
    Wc, adj = prepare(m) if mode == "fade_v2" else (W0, None)
    up, lat, fwd = frame(m); H = m["heads"]; res = {}
    for b in range(1, len(nm)):
        d = segs[b][1] - segs[b][0]; d /= np.linalg.norm(d)
        axes = sorted(((abs(a @ d), k, a) for k, a in (("lat", lat), ("fwd", fwd), ("up", up))), key=lambda t: t[0])[:2]
        sub = [b]; chg = True
        while chg:
            chg = False
            for i, p in enumerate(par):
                if p in sub and i not in sub: sub.append(i); chg = True
        grp = sub + [par[b]]; w = sum(np.where(I == g, W0, 0).sum(1) for g in grp)
        sel = np.where((m["op"] > 0.3) & (w >= 0.5) & (np.linalg.norm(m["X"] - H[b], axis=1) < 0.25) & ~rest)[0]
        Xs, Cs, Is, Ws, O0 = m["X"][sel], m["cov"][sel], I[sel], Wc[sel], o_rest[sel]; Xh = np.c_[Xs, np.ones(len(sel))]
        curves = {}
        for _, k, a in axes:
            for sg in (1, -1):
                cnt = []
                for ang in ANG:
                    if ang > AMAX.get(nm[b], 150): break
                    Rm = rot(a, sg * ang); G = np.tile(np.eye(4), (len(nm), 1, 1))
                    T = np.eye(4); T[:3, :3] = Rm; T[:3, 3] = H[b] - Rm @ H[b]; G[sub] = T
                    M = np.einsum("nk,nkij->nij", Ws, G[Is]); A = M[:, :3, :3]
                    Xp = np.einsum("nij,nj->ni", A, Xs) + M[:, :3, 3]; covp = A @ Cs @ np.transpose(A, (0, 2, 1))
                    op_ = prot(segs, G, Xp, covp); o = (op_ > 0.02) & (op_ - O0 > 0.01)
                    if mode == "fade_v2":
                        pb = np.einsum("nkij,nj->nki", G[Is][:, :, :3, :], Xh); dd = np.linalg.norm(pb - Xp[:, None], axis=2)
                        sf = (np.where(adj[sel], 0, Ws) * dd).sum(1); o &= np.exp(-(sf / 0.025) ** 2) >= 0.5
                    cnt.append(int(o.sum()))
                curves[f"{k}{'+' if sg > 0 else '-'}"] = cnt
        worst = np.max(np.array([c for c in curves.values()]), 0)
        onset = {th: next((ANG[i] for i, c in enumerate(worst) if c >= th), None) for th in (1, 5, 10)}
        res[nm[b]] = dict(curves=curves, worst=worst.tolist(), onset=onset)
    return res


if __name__ == "__main__":
    out = {}
    for mode, src in (("noclamp", "noclamp"), ("clamp", "clamp"), ("fade_v2", "clamp")):
        out[mode] = run(load(SRC[src]), mode); print(mode, "done", flush=True)
    json.dump(dict(angles=ANG, res=out), open(f"{OUT}/joint_onset.json", "w"), ensure_ascii=False, indent=1)
    print(f"{'joint':6s} | onset(>=1 / >=5 / >=10 splats) noclamp | clamp | fade_v2")
    for n in out["clamp"]:
        f = lambda md: "/".join(str(out[md][n]["onset"][t]) if out[md][n]["onset"][t] is not None else "-" for t in (1, 5, 10))
        print(f"{CN[n]:6s} | {f('noclamp'):14s} | {f('clamp'):14s} | {f('fade_v2')}")
