"""2026-12-17: sweep fade width F0 for joint_fade.py's 'fade' fix; side effect = splats faded below half opacity."""
import sys, json
sys.argv = sys.argv[:1]
from joint_fix import *
m = load(SRC["clamp"]); nm, par = m["names"], m["par"]; segs = segments(m); I, W0 = m["I"], m["W"]
G0 = np.tile(np.eye(4), (len(nm), 1, 1)); rest = prot(segs, G0, m["X"], m["cov"]) > 0.02; Xh = np.c_[m["X"], np.ones(len(I))]
out = {}
for F0 in (0.02, 0.03, 0.04, 0.06, 0.08, 1e9):
    tot = 0; faded = 0; per = {}
    for b, tag, G, sub in tests(m):
        grp = list(sub) + [par[b]]; w = sum(np.where(I == g, W0, 0).sum(1) for g in grp)
        sel0 = (w >= 0.5) & (np.linalg.norm(m["X"] - m["heads"][b], axis=1) < 0.25) & (m["op"] > 0.3)
        Xp, covp = deform(m, G, "lbs"); pb = np.einsum("nkij,nj->nki", G[I][:, :, :3, :], Xh)
        spread = (W0 * np.linalg.norm(pb - Xp[:, None], axis=2)).sum(1); f = np.exp(-(spread / F0) ** 2)
        fl = sel0 & (m["op"] * f > 0.3) & (prot(segs, G, Xp, covp) > 0.02) & ~rest
        tot += int(fl.sum()); faded += int(((f < 0.5) & (m["op"] > 0.3)).sum()); per[CN[nm[b]]] = per.get(CN[nm[b]], 0) + int(fl.sum())
    out[F0] = dict(protrude=tot, faded_per_test=round(faded / 84, 1), per=per)
    print(f"F0 {F0*100 if F0 < 1 else 'off'} cm: protruding {tot}, opaque splats faded below half per bend {faded/84:.1f}", flush=True)
json.dump({str(k): v for k, v in out.items()}, open(f"{OUT}/joint_fade_sweep.json", "w"), ensure_ascii=False, indent=1)
