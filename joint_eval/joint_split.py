"""2026-12-17: split every splat that straddles a skeleton joint into two halves (one per side of the joint plane),
each half fully following the bone on its side. Truncated-Gaussian moment matching per half; opacity keeps the half's mass.
Then same pose / metric / renders as joint_sim.py + rest-pose fidelity (split vs original at rest, PSNR)."""
import sys, math, json, numpy as np
sys.argv = sys.argv[:1]
from joint_sim import *
from plyfile import PlyElement
K = 2.0          # split if the joint plane cuts the splat within K sigma
BRANCH_CHILD_DIR = os.environ.get('BRANCH_CHILD_DIR', '0') == '1'
SKIP_BRANCH = os.environ.get('SKIP_BRANCH', '1') == '1'
RMAX = 0.22      # only splats whose centre is within RMAX (m) of the joint (perpendicular), avoids far torso splats
Phi = lambda a: 0.5 * (1 + np.vectorize(math.erf)(a / math.sqrt(2)))
phi = lambda a: np.exp(-0.5 * a * a) / math.sqrt(2 * math.pi)

def split(m):
    nm, par, H = m["names"], m["par"], m["heads"]
    child = {}
    for c, p in enumerate(par):
        if p >= 0: child.setdefault(p, []).append(c)
    X, cov, I, W, v = m["X"].copy(), m["cov"].copy(), m["I"].copy(), m["W"].copy(), m["v"].copy()
    op = m["op"].copy(); log = []; src = np.full(len(X), -1)
    for c in range(len(nm)):
        p = par[c]
        if p < 0: continue
        J = H[c]; dP = J - H[p]; dP /= np.linalg.norm(dP) + 1e-12
        kids = child.get(c, [])
        if kids: dC = H[kids[0]] - J; dC /= np.linalg.norm(dC) + 1e-12; n = dP + dC
        else: n = dP.copy()
        if SKIP_BRANCH and len(child.get(p, [])) > 1: continue   # Hips->UpLeg/Spine, Spine2->Shoulder/Neck: not split
        if BRANCH_CHILD_DIR and len(child.get(p, [])) > 1 and kids: n = dC.copy()   # Hips->UpLeg, Spine2->Shoulder/Neck
        if np.linalg.norm(n) < 1e-6: n = dP
        n /= np.linalg.norm(n)
        wPC = np.where(I == p, W, 0).sum(1) + np.where(I == c, W, 0).sum(1)
        r = X - J; t = r @ n; perp = np.linalg.norm(r - t[:, None] * n, axis=1)
        s = np.sqrt(np.einsum("i,nij,j->n", n, cov, n))
        sel = np.where((wPC >= 0.5) & (perp < RMAX) & (np.abs(t) < K * s) & (op > 0.02))[0]
        if len(sel) == 0: continue
        a = (-t[sel]) / s[sel]                       # plane position in std units (plane at t=0)
        Sn = np.einsum("nij,j->ni", cov[sel], n)     # Sigma n
        outer = np.einsum("ni,nj->nij", Sn, Sn) / (s[sel] ** 2)[:, None, None]
        new = []
        for side, sign in (("C", 1.0), ("P", -1.0)):  # C side: n.(x-J) > 0
            aa = a * sign                             # lower truncation point in std units for this side
            pm = 1 - Phi(aa); pm = np.maximum(pm, 1e-6); lam = phi(aa) / pm
            mu = X[sel] + sign * Sn / s[sel][:, None] * lam[:, None]
            vf = np.maximum(1 + aa * lam - lam ** 2, 1e-4)
            cv = cov[sel] + outer * (vf - 1)[:, None, None]
            o = np.clip(op[sel] * pm * np.sqrt(np.linalg.det(cov[sel]) / np.linalg.det(cv)), 1e-4, 0.995)
            ii, ww = I[sel].copy(), W[sel].copy()
            own, other = (c, p) if side == "C" else (p, c)
            ii[ii == other] = own
            new.append((mu, cv, o, ii, ww))
        # replace originals by the C half, append the P half
        mu, cv, o, ii, ww = new[0]; X[sel], cov[sel], op[sel], I[sel], W[sel] = mu, cv, o, ii, ww; src[sel] = c
        mu, cv, o, ii, ww = new[1]
        X = np.r_[X, mu]; cov = np.r_[cov, cv]; op = np.r_[op, o]; I = np.r_[I, ii]; W = np.r_[W, ww]; v = np.r_[v, v[sel]]; src = np.r_[src, np.full(len(sel), c)]
        log.append((nm[p] + "->" + nm[c], len(sel)))
    v = v.copy(); v["opacity"] = np.log(op / (1 - op)).astype(np.float32)
    out = dict(m); out.update(X=X, cov=cov, I=I, W=W, v=v, op=op, src=src)
    return out, log

m0 = load(SRC[os.environ.get("SPLIT_SRC", "noclamp")]); ms, log = split(m0)
print("split per joint:", log); print("splats", len(m0["X"]), "->", len(ms["X"]))
G, segs, legb = pose(m0)
res = {}
for key, m, mode in (("lbs", m0, "lbs"), ("split", ms, "lbs")):
    Xp, covp = deform(m, G, mode); res[key] = protrude(m, Xp, covp, G, segs, legb); write_posed(m, Xp, covp, f"{OUT}/posed_{key}.ply")
print("protrude lbs", res["lbs"], "split", res["split"])
# rest-pose fidelity: render original vs split at rest from 8 views around the body
write_posed(m0, m0["X"], m0["cov"], f"{OUT}/rest_orig.ply"); write_posed(ms, ms["X"], ms["cov"], f"{OUT}/rest_split.ply")
ix = {n: i for i, n in enumerate(m0["names"])}; H = m0["heads"]
up = H[ix["Head"]] - H[ix["Hips"]]; up /= np.linalg.norm(up); ctr = H[ix["Hips"]]
lat = H[ix["RightUpLeg"]] - H[ix["LeftUpLeg"]]; lat /= np.linalg.norm(lat); fw = np.cross(up, lat)
ps = []
for k in range(8):
    th = 2 * math.pi * k / 8; dirv = math.cos(th) * fw + math.sin(th) * lat
    a = np.asarray(render(f"{OUT}/rest_orig.ply", ctr + 3.2 * dirv, ctr, up, 700, 900)).astype(float)
    b = np.asarray(render(f"{OUT}/rest_split.ply", ctr + 3.2 * dirv, ctr, up, 700, 900)).astype(float)
    ps.append(10 * math.log10(255 ** 2 / max(((a - b) ** 2).mean(), 1e-9)))
print("rest PSNR split vs original (8 views):", [round(x, 1) for x in ps], "mean", round(float(np.mean(ps)), 2))
json.dump(dict(branch_child_dir=BRANCH_CHILD_DIR, skip_branch=SKIP_BRANCH, split_log=log, splats=[len(m0["X"]), len(ms["X"])], protrude=res, rest_psnr=ps), open(f"{OUT}/joint_split.json", "w"), ensure_ascii=False, indent=1)
