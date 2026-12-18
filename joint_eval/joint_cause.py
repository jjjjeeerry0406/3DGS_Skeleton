"""2026-12-17: root-cause breakdown of joint protrusion (ashin SH, all-joint test of joint_all.py).
For every newly protruding splat in noclamp and clamp exports record:
  cross   : its 2-sigma long axis reaches across the bent joint plane (joint-crossing; what the clamp fixes)
  spread  : how far apart its bones place it (sum_k w_k |G_k x - M x|); > 2 cm = LBS blending / 'webbing'
  contact : at REST it lies within 3 cm of the capsules of two body parts that are not parent/child
            (arm against torso, thigh against thigh, hand at hip) = weights bled across touching parts
  big     : 2-sigma long axis > 6 cm
Also: in the whole body, how many splats are in contact zones / have mixed weights, for reference."""
import json, sys
sys.argv = sys.argv[:1]
from joint_all import *

PART = {"Hips": "torso", "Spine": "torso", "Spine1": "torso", "Spine2": "torso", "Neck": "head", "Head": "head",
        "LeftShoulder": "torso", "RightShoulder": "torso", "LeftArm": "Larm", "LeftForeArm": "Larm", "LeftHand": "Larm",
        "RightArm": "Rarm", "RightForeArm": "Rarm", "RightHand": "Rarm", "LeftUpLeg": "Lleg", "LeftLeg": "Lleg",
        "LeftFoot": "Lleg", "LeftToeBase": "Lleg", "RightUpLeg": "Rleg", "RightLeg": "Rleg", "RightFoot": "Rleg", "RightToeBase": "Rleg"}


def analyse(m):
    nm, par = m["names"], m["par"]; segs = segments(m); I, W = m["I"], m["W"]; n = len(I)
    G0 = np.tile(np.eye(4), (len(nm), 1, 1)); rest = prot(segs, G0, m["X"], m["cov"]) > 0.02
    # rest distance to each body part's capsules
    parts = sorted(set(PART.values())); dpart = np.full((n, len(parts)), np.inf)
    for b, (a, c, r) in segs.items():
        k = parts.index(PART[nm[b]]); dpart[:, k] = np.minimum(dpart[:, k], seg_dist(m["X"], a, c) - r)
    near = dpart < 0.03; contact = near.sum(1) >= 2
    dom = I[np.arange(n), W.argmax(1)]; ownp = np.array([parts.index(PART[nm[d]]) for d in dom])
    wpart = np.zeros((n, len(parts)))
    for k in range(4): np.add.at(wpart, (np.arange(n), [parts.index(PART[nm[b]]) for b in I[:, k]]), W[:, k])
    foreign = 1 - wpart[np.arange(n), ownp]                 # weight on body parts other than its own
    ev, evec = np.linalg.eigh(m["cov"]); L = 2 * np.sqrt(ev[:, 2]); big = L > 0.06
    Xh = np.c_[m["X"], np.ones(n)]; rows = {}; allfl = np.zeros(n, bool)
    for b, tag, G, sub in tests(m):
        grp = list(sub) + [par[b]]; w = sum(np.where(I == g, W, 0).sum(1) for g in grp)
        sel = (m["op"] > 0.3) & (w >= 0.5) & (np.linalg.norm(m["X"] - m["heads"][b], axis=1) < 0.25)
        Xp, covp = deform(m, G, "lbs"); fl = sel & (prot(segs, G, Xp, covp) > 0.02) & ~rest
        if not fl.any(): continue
        pb = np.einsum("nkij,nj->nki", G[I][:, :, :3, :], Xh); spread = (W * np.linalg.norm(pb - Xp[:, None], axis=2)).sum(1)
        d = segs[b][1] - segs[b][0]; d /= np.linalg.norm(d); t = (m["X"] - m["heads"][b]) @ d
        ext = 2 * np.sqrt(np.einsum("i,nij,j->n", d, m["cov"], d)); cross = np.abs(t) < ext
        r = rows.setdefault(CN[nm[b]], dict(n=0, cross=0, spread=0, contact=0, foreign=0, big=0))
        r["n"] += int(fl.sum()); r["cross"] += int((fl & cross).sum()); r["spread"] += int((fl & (spread > 0.02)).sum())
        r["contact"] += int((fl & contact).sum()); r["foreign"] += int((fl & (foreign > 0.1)).sum()); r["big"] += int((fl & big).sum())
        allfl |= fl
    ok = m["op"] > 0.3
    body = dict(contact=round(float(contact[ok].mean()) * 100, 1), foreign=round(float((foreign[ok] > 0.1).mean()) * 100, 1),
                big=round(float(big[ok].mean()) * 100, 1))
    uniq = dict(n=int(allfl.sum()), contact=round(float(contact[allfl].mean()) * 100, 1),
                foreign=round(float((foreign[allfl] > 0.1).mean()) * 100, 1), big=round(float(big[allfl].mean()) * 100, 1))
    return rows, body, uniq


if __name__ == "__main__":
    out = {}
    for mode in ("noclamp", "clamp"):
        rows, body, uniq = analyse(load(SRC[mode])); out[mode] = dict(rows=rows, body_pct=body, flagged_pct=uniq)
        tot = {k: sum(r[k] for r in rows.values()) for k in ("n", "cross", "spread", "contact", "foreign", "big")}
        print(mode, "total", tot); print("  whole body % (contact / foreign>10% / big):", body, " flagged unique %:", uniq)
        for j, r in rows.items(): print(f"  {j:5s}", r)
    json.dump(out, open(f"{OUT}/joint_cause.json", "w"), ensure_ascii=False, indent=1)
