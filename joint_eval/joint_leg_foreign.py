"""2026-12-17: which bones put 'foreign' weight on the leg splats that fade during hip bends (thigh holes)?
Then test 'limb clean': remove weights an arm bone puts on a leg-dominated splat (and leg on arm), renormalise;
metrics: protruding, tearing, leg splats faded (frgn 2.5 cm hard cut) during hip bends."""
import sys
sys.argv = sys.argv[:1]
from joint_fix import *
m = load(SRC["clamp"]); nm, par = m["names"], m["par"]; segs = segments(m); I, W0 = m["I"], m["W"]; n = len(I)
G0 = np.tile(np.eye(4), (len(nm), 1, 1)); rest = prot(segs, G0, m["X"], m["cov"]) > 0.02; Xh = np.c_[m["X"], np.ones(n)]
part = lambda b: "arm" if ("Arm" in nm[b] or "Hand" in nm[b]) else ("leg" if ("Leg" in nm[b] or "Foot" in nm[b] or "Toe" in nm[b]) else "torso")
P = np.array([part(b) for b in range(len(nm))])
def adjmask(I, W):
    dom = I[np.arange(len(I)), W.argmax(1)]; ch = {b: {i for i, p in enumerate(par) if p == b} for b in range(len(nm))}
    a = np.zeros_like(W, bool)
    for k in range(4):
        b = I[:, k]; a[:, k] = (b == dom) | (b == par[dom]) | np.array([bb in ch[d] for bb, d in zip(b, dom)])
    return a, dom
adj, dom = adjmask(I, W0)
# composition of foreign weight on leg-dominated splats
legd = P[dom] == "leg"; comp = {}
for k in range(4):
    sel = legd & ~adj[:, k] & (W0[:, k] > 0.05)
    for b in np.unique(I[sel, k]): comp[nm[b]] = comp.get(nm[b], 0) + int((I[sel, k] == b).sum())
print("leg splats with >5% foreign weight, by bone:", dict(sorted(comp.items(), key=lambda t: -t[1])))
Wc = W0.copy()
cross = (P[I] != P[dom][:, None]) & (P[I] != "torso") & (P[dom][:, None] != "torso")      # arm<->leg weights
Wc[cross] = 0; Wc /= Wc.sum(1, keepdims=True); print("splats changed by limb clean:", int(cross.any(1).sum()))
pairs = neighbour_pairs(m["X"], m["op"] > 0.3); d0 = np.linalg.norm(m["X"][pairs[:, 0]] - m["X"][pairs[:, 1]], axis=1)
for name, W in (("base", W0), ("limbclean", Wc)):
    a, dm = adjmask(I, W); mm = dict(m); mm["W"] = W; tot = dict(prot=0, tear=0, leg_hip=0, prot_cut=0)
    for b, tag, G, sub in tests(mm):
        grp = list(sub) + [par[b]]; w = sum(np.where(I == g, W0, 0).sum(1) for g in grp)
        near = np.linalg.norm(m["X"] - m["heads"][b], axis=1) < 0.25; sel0 = (w >= 0.5) & near & (m["op"] > 0.3)
        Xp, covp = deform(mm, G, "lbs"); pb = np.einsum("nkij,nj->nki", G[I][:, :, :3, :], Xh); dd = np.linalg.norm(pb - Xp[:, None], axis=2)
        sf = (np.where(a, 0, W) * dd).sum(1); f = np.where(np.exp(-(sf / 0.025) ** 2) < 0.5, 0, 1); o = prot(segs, G, Xp, covp)
        tot["prot"] += int((sel0 & (o > 0.02) & ~rest).sum()); tot["prot_cut"] += int((sel0 & (f > 0) & (o > 0.02) & ~rest).sum())
        tot["tear"] += int((np.linalg.norm(m["X"][pairs[:, 0]] - m["heads"][b], axis=1) < 0.25).__and__(np.linalg.norm(Xp[pairs[:, 0]] - Xp[pairs[:, 1]], axis=1) - d0 > 0.03).sum())
        if nm[b] in ("LeftUpLeg", "RightUpLeg"): tot["leg_hip"] += int(((m["op"] > 0.3) & (f == 0) & (P[dm] == "leg")).sum())
    print(name, tot, flush=True)
