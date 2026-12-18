"""2026-12-17: bend EVERY skeleton joint (ashin SH) and count splats that newly stick out of the body.
Each joint = head of bone b (between parent(b) and b). The subtree of b is rotated about that head, 4 directions
(+/- about the two body axes most perpendicular to the bone).  Angle per joint in ANG.
Metric (same as joint_sim): 2-sigma long-axis ends vs capsules of ALL bones (radius = rest 95th pct of dominant splats),
> 2 cm outside -> protruding.  Count only splats (opacity>0.3) within 25 cm of the joint that weigh >= 50% on
parent(b)+subtree(b) and were NOT protruding at rest ("new").  Modes: noclamp vs clamp (production export).
Outputs joint_all.json, then (stage 2) renders the worst direction of each joint, red = new protruding."""
import json, sys
sys.argv = sys.argv[:1]
from joint_sim import *
from plyfile import PlyElement

CN = {"Spine": "下腰", "Spine1": "中腰", "Spine2": "胸", "Neck": "頸根", "Head": "頸", "LeftShoulder": "左鎖骨", "LeftArm": "左肩",
      "LeftForeArm": "左肘", "LeftHand": "左腕", "RightShoulder": "右鎖骨", "RightArm": "右肩", "RightForeArm": "右肘", "RightHand": "右腕",
      "LeftUpLeg": "左髖", "LeftLeg": "左膝", "LeftFoot": "左踝", "LeftToeBase": "左腳趾", "RightUpLeg": "右髖", "RightLeg": "右膝",
      "RightFoot": "右踝", "RightToeBase": "右腳趾"}
ANG = {"Spine": 45, "Spine1": 45, "Spine2": 45, "Neck": 45, "Head": 45, "LeftShoulder": 30, "RightShoulder": 30,
       "LeftToeBase": 45, "RightToeBase": 45}          # others 90


def frame(m):
    nm, H = m["names"], m["heads"]; ix = {n: i for i, n in enumerate(nm)}
    up = H[ix["Head"]] - H[ix["Hips"]]; up /= np.linalg.norm(up)
    lat = H[ix["RightUpLeg"]] - H[ix["LeftUpLeg"]]; lat -= (lat @ up) * up; lat /= np.linalg.norm(lat)
    fwd = np.cross(up, lat)
    toe = H[ix["LeftToeBase"]] - H[ix["LeftFoot"]]
    if toe @ fwd < 0: fwd = -fwd
    return up, lat, fwd


def desc(par, b):
    out = {b}; ch = True
    while ch:
        ch = False
        for i, p in enumerate(par):
            if p in out and i not in out: out.add(i); ch = True
    return out


def segments(m):
    nm, par, H, I, W, X = m["names"], m["par"], m["heads"], m["I"], m["W"], m["X"]
    dom = I[np.arange(len(I)), W.argmax(1)]; ok = m["op"] > 0.3; segs = {}
    for b in range(len(nm)):
        ch = [i for i, p in enumerate(par) if p == b]
        if nm[b] == "Spine2": ch = [nm.index("Neck")]
        if nm[b] == "Hips": ch = [nm.index("Spine")]
        if ch: end = H[ch[0]]
        else:
            P = X[(dom == b) & ok] - H[b]; d = P.mean(0); d /= np.linalg.norm(d); end = H[b] + d * np.percentile(P @ d, 95)
        P = X[(dom == b) & ok]; segs[b] = (H[b], end, np.percentile(seg_dist(P, H[b], end), 95))
    return segs


def outside(segs, G, P):
    best = np.full(len(P), np.inf)
    for b, (a, c, r) in segs.items():
        best = np.minimum(best, seg_dist(P, G[b][:3, :3] @ a + G[b][:3, 3], G[b][:3, :3] @ c + G[b][:3, 3]) - r)
    return best


def prot(segs, G, Xp, covp):
    ev, evec = np.linalg.eigh(covp); v = evec[:, :, 2]; s = np.sqrt(np.maximum(ev[:, 2], 0))
    return np.maximum(outside(segs, G, Xp + 2 * s[:, None] * v), outside(segs, G, Xp - 2 * s[:, None] * v))


def tests(m):
    up, lat, fwd = frame(m); nm, par, H = m["names"], m["par"], m["heads"]; segs = segments(m)
    for b in range(1, len(nm)):
        d = segs[b][1] - segs[b][0]; d /= np.linalg.norm(d)
        axes = sorted(((abs(a @ d), k, a) for k, a in (("lat", lat), ("fwd", fwd), ("up", up))), key=lambda t: t[0])[:2]
        sub = sorted(desc(par, b)); ang = ANG.get(nm[b], 90)
        for _, k, a in axes:
            for sg in (1, -1):
                Rm = rot(a, sg * ang); G = np.tile(np.eye(4), (len(nm), 1, 1))
                T = np.eye(4); T[:3, :3] = Rm; T[:3, 3] = H[b] - Rm @ H[b]; G[sub] = T
                yield b, f"{k}{'+' if sg > 0 else '-'}{ang}", G, sub


if __name__ == "__main__":
    data = {k: load(p) for k, p in SRC.items()}
    res = {}
    for mode, m in data.items():
        segs = segments(m); I, W = m["I"], m["W"]; G0 = np.tile(np.eye(4), (len(m["names"]), 1, 1))
        rest = prot(segs, G0, m["X"], m["cov"]) > 0.02
        for b, tag, G, sub in tests(m):
            grp = list(sub) + [m["par"][b]]
            w = sum(np.where(I == g, W, 0).sum(1) for g in grp)
            sel = (m["op"] > 0.3) & (w >= 0.5) & (np.linalg.norm(m["X"] - m["heads"][b], axis=1) < 0.25)
            Xp, covp = deform(m, G, "lbs"); o = prot(segs, G, Xp, covp)
            new = sel & (o > 0.02) & ~rest
            res.setdefault(m["names"][b], {}).setdefault(mode, {})[tag] = dict(
                new=int(new.sum()), sel=int(sel.sum()), p995_cm=round(float(np.percentile(o[sel], 99.5)) * 100, 1),
                max_cm=round(float(o[sel & ~rest].max()) * 100, 1) if (sel & ~rest).any() else 0)
        print(mode, "done", flush=True)
    json.dump(res, open(f"{OUT}/joint_all.json", "w"), ensure_ascii=False, indent=1)
    for n, r in res.items():
        nc, cl = r["noclamp"], r["clamp"]
        wn = max(nc, key=lambda t: nc[t]["new"]); wc = max(cl, key=lambda t: cl[t]["new"])
        print(f"{CN[n]:6s} noclamp sum {sum(v['new'] for v in nc.values()):4d} worst {wn} {nc[wn]['new']:3d} | "
              f"clamp sum {sum(v['new'] for v in cl.values()):4d} worst {wc} {cl[wc]['new']:3d}  (sel {nc[wn]['sel']})")
