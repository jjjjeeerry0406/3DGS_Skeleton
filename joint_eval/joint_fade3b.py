"""2026-12-17: hybrid fade = exp(-(spread_foreign/Ff)^2) * exp(-(spread_adjacent/Fa)^2), optional hard cut
(opacity 0 when the fade factor < 0.5, else unchanged) to avoid half-transparent leftovers ('dots').
Metrics: protruding, leg splats faded during hip bends (thigh holes), half-faded leftovers near the bent joint
(original opacity > 0.3, faded opacity 0.03-0.3 = visible dots)."""
import sys
sys.argv = sys.argv[:1]
exec(open("joint_fade2.py").read().split("VARS =")[0].replace('"""', "'''", 2) if False else "")
from joint_fix import *
m = load(SRC["clamp"]); nm, par = m["names"], m["par"]; segs = segments(m); I, W0 = m["I"], m["W"]; n = len(I)
G0 = np.tile(np.eye(4), (len(nm), 1, 1)); rest = prot(segs, G0, m["X"], m["cov"]) > 0.02; Xh = np.c_[m["X"], np.ones(n)]
dom = I[np.arange(n), W0.argmax(1)]; ch = {b: {i for i, p in enumerate(par) if p == b} for b in range(len(nm))}
adj = np.zeros_like(W0, bool)
for k in range(4):
    b = I[:, k]; adj[:, k] = (b == dom) | (b == par[dom]) | np.array([bb in ch[d] for bb, d in zip(b, dom)])
LEG = [nm.index(x) for x in nm if "Leg" in x or "Foot" in x or "Toe" in x]
VARS = [("frgn2.5 cut", 0.025, 1e9, True), ("frgn1.5 cut", 0.015, 1e9, True), ("frgn2.5+adj12 cut", 0.025, 0.12, True), ("frgn1.5+adj12 cut", 0.015, 0.12, True),
        ("all4", 0.04, 0.04, False), ("frgn2.5", 0.025, 1e9, False), ("frgn2.5+adj8", 0.025, 0.08, False),
        ("frgn2.5+adj6", 0.025, 0.06, False), ("frgn2+adj8", 0.02, 0.08, False),
        ("frgn2.5+adj8 cut", 0.025, 0.08, True), ("all4 cut", 0.04, 0.04, True)]
res = {v[0]: dict(prot=0, leg_hip=0, dots=0) for v in VARS}
for b, tag, G, sub in tests(m):
    grp = list(sub) + [par[b]]; w = sum(np.where(I == g, W0, 0).sum(1) for g in grp)
    near = np.linalg.norm(m["X"] - m["heads"][b], axis=1) < 0.25; sel0 = (w >= 0.5) & near & (m["op"] > 0.3)
    Xp, covp = deform(m, G, "lbs"); pb = np.einsum("nkij,nj->nki", G[I][:, :, :3, :], Xh); d = np.linalg.norm(pb - Xp[:, None], axis=2)
    sf = (np.where(adj, 0, W0) * d).sum(1); sa = (np.where(adj, W0, 0) * d).sum(1); o = prot(segs, G, Xp, covp)
    for name, Ff, Fa, cut in VARS:
        f = np.exp(-(sf / Ff) ** 2) * np.exp(-(sa / Fa) ** 2) if name.startswith("frgn") else np.exp(-((sf + sa) / Ff) ** 2)
        if cut: f = np.where(f < 0.5, 0.0, 1.0)
        op = m["op"] * f; r = res[name]
        r["prot"] += int((sel0 & (op > 0.3) & (o > 0.02) & ~rest).sum())
        r["dots"] += int((near & (m["op"] > 0.3) & (op > 0.03) & (op < 0.3)).sum())
        if nm[b] in ("LeftUpLeg", "RightUpLeg"): r["leg_hip"] += int(((m["op"] > 0.3) & (f < 0.5) & np.isin(dom, LEG)).sum())
for k, r in res.items(): print(f"{k:18s} {r}")
import json; json.dump(res, open(f"{OUT}/joint_fade3b.json", "w"), indent=1)
