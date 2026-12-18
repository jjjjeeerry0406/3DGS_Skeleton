"""2026-12-18: same onset test as joint_onset.py / joint_onset_natural.py (production clamp export, every joint along its
natural motions, 0..150 deg step 5) for every person, to check whether captures with arms / legs held apart
(feng A-pose + legs apart, child T-pose, snowbaby A-pose) protrude less than ashin (arms against the body).
Also: share of splats whose weights mix two body parts (arm+torso, leg+leg, arm+leg), the LBS-webbing source."""
import json, sys
sys.argv = sys.argv[:1]
from joint_onset import *
import joint_onset as _jo
def segments(m):   # as joint_all.segments, but a bone that owns no visible splat (child) gets a 3 cm capsule
    nm, par, H, I, W, X = m["names"], m["par"], m["heads"], m["I"], m["W"], m["X"]
    dom = I[np.arange(len(I)), W.argmax(1)]; ok = m["op"] > 0.3; segs = {}
    for b in range(len(nm)):
        ch = [i for i, p in enumerate(par) if p == b]
        if nm[b] == "Spine2": ch = [nm.index("Neck")]
        if nm[b] == "Hips": ch = [nm.index("Spine")]
        P = X[(dom == b) & ok]
        if ch: end = H[ch[0]]
        elif len(P) >= 3:
            Q = P - H[b]; d = Q.mean(0); d /= np.linalg.norm(d); end = H[b] + d * np.percentile(Q @ d, 95)
        else: end = H[b] + (H[b] - H[par[b]]) * 0.5
        segs[b] = (H[b], end, np.percentile(seg_dist(P, H[b], end), 95) if len(P) >= 3 else 0.03)
    return segs
_jo.segments = segments
R = "/mnt/d/fbody_3dgs"
PEOPLE = {"ashin": f"{R}/results_ashin/rig_3dgs/ue_export", "feng": f"{R}/results_feng/rig_3dgs_r60/ue_export",
          "snowbaby": f"{R}/results_snowbaby/rig_3dgs/ue_export", "child": f"{R}/results_child/rig_3dgs_r30/ue_export"}
NATD = {"LeftUpLeg": ("前", "外"), "RightUpLeg": ("前", "外"), "LeftLeg": ("後",), "RightLeg": ("後",),
        "LeftArm": ("前", "外", "上"), "RightArm": ("前", "外", "上"), "LeftForeArm": ("前", "上"), "RightForeArm": ("前", "上"),
        "Spine": ("前",), "Spine1": ("前",), "Spine2": ("前",), "Neck": ("前",), "Head": ("前",),
        "LeftShoulder": ("上",), "RightShoulder": ("上",), "LeftFoot": ("上", "前"), "RightFoot": ("上", "前"),
        "LeftHand": ("外",), "RightHand": ("外",), "LeftToeBase": ("上",), "RightToeBase": ("上",)}
out = {}
for who, src in PEOPLE.items():
    m = load(src); nm = m["names"]; segs = segments(m); up, lat, fwd = frame(m); H = m["heads"]; ctr = H[0]
    def motion(b, axis, sg):
        a = {"lat": lat, "fwd": fwd, "up": up}[axis]; e = segs[b][1] - segs[b][0]; dl = rot(a, sg * 20) @ e - e
        side = np.sign((H[b] - ctr) @ lat) or 1
        c = {"前": dl @ fwd, "後": -dl @ fwd, "外": side * (dl @ lat), "內": -side * (dl @ lat), "上": dl @ up, "下": -dl @ up}
        return max(c, key=c.get)
    res = run(m, "clamp"); row = {}
    for n in nm[1:]:
        if n not in NATD: continue
        b = nm.index(n); best = None
        for strict in (True, False):
            if best is not None: break
            for key, c in res[n]["curves"].items():
                mv = motion(b, key[:-1], 1 if key[-1] == "+" else -1)
                if strict and mv not in NATD[n]: continue
                on1 = next((ANG[i] for i, x in enumerate(c) if x >= 1), None); on5 = next((ANG[i] for i, x in enumerate(c) if x >= 5), None)
                cand = (on5 if on5 is not None else 999, on1 if on1 is not None else 999, mv, on1, on5, max(c), c, key)
                if best is None or cand[:2] < best[:2]: best = cand
        row[n] = dict(key=best[7], dir=best[2], onset1=best[3], onset5=best[4], peak=best[5], curve=best[6])
    part = np.array([1 if ("Arm" in x or "Hand" in x or "Shoulder" in x) else 2 if ("Leg" in x or "Foot" in x or "Toe" in x) else 0 for x in nm])
    side = np.array([1 if x.startswith("Left") else 2 if x.startswith("Right") else 0 for x in nm])
    grp = part * 3 + side; I, W = m["I"], m["W"]; n_ = len(I); vis = m["op"] > 0.3
    g = grp[I]; dom = g[np.arange(n_), W.argmax(1)]
    mixed = ((g != dom[:, None]) & (W > 0.2)).any(1) & vis
    # arm<->torso (armpit), left leg<->right leg (crotch), arm<->leg (hands at the hips)
    kinds = {"arm_torso": lambda a, b: {a // 3, b // 3} == {0, 1}, "leg_leg": lambda a, b: a // 3 == 2 and b // 3 == 2 and a != b,
             "arm_leg": lambda a, b: {a // 3, b // 3} == {1, 2}}
    mk = {}
    for k, f in kinds.items():
        hit = np.zeros(n_, bool)
        for j in range(4):
            hit |= np.array([f(a, b) for a, b in zip(dom, g[:, j])]) & (W[:, j] > 0.2)
        mk[k] = int((hit & vis).sum())
    out[who] = dict(n=int(n_), visible=int(vis.sum()), mixed=int(mixed.sum()), mixed_kinds=mk, joints=row,
                    total_peak=int(sum(r["peak"] for r in row.values())))
    print(who, n_, "mixed", int(mixed.sum()), mk, "sum of peaks", out[who]["total_peak"], flush=True)
json.dump(dict(angles=ANG, people=out), open(f"{OUT}/joint_onset_people.json", "w"), ensure_ascii=False, indent=1)
print(f"{'joint':6s}", "  ".join(f"{p:>20s}" for p in PEOPLE))
for n in NATD:
    cells = []
    for p in PEOPLE:
        r = out[p]["joints"].get(n)
        cells.append("-" if r is None else f"{r['dir']}{r['onset1'] or '無'}/{r['onset5'] or '-'}/峰{r['peak']}")
    print(f"{CN[n]:5s}", "  ".join(f"{c:>20s}" for c in cells))
