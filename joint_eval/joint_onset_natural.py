"""2026-12-18: label each tested direction of joint_onset.json with the motion it makes (end of the bone moves
forward / backward / outward / inward / up / down) and report the onset angle for the natural motions:
hip flex (thigh forward), hip abduct (thigh outward), knee flex (shin backward), arm raise forward / sideways,
elbow flex (forearm forward), spine / neck bend forward, clavicle shrug (up), ankle (toes up / down), wrist (both)."""
import json, sys
sys.argv = sys.argv[:1]
from joint_all import *
m = load(SRC["clamp"]); nm = m["names"]; segs = segments(m); up, lat, fwd = frame(m); H = m["heads"]; ctr = H[0]
D = json.load(open(f"{OUT}/joint_onset.json")); A = D["angles"]
def motion(b, axis, sg):
    a = {"lat": lat, "fwd": fwd, "up": up}[axis]; e = segs[b][1] - segs[b][0]; dl = rot(a, sg * 20) @ e - e
    side = np.sign((H[b] - ctr) @ lat) or 1
    c = {"前": dl @ fwd, "後": -dl @ fwd, "外": side * (dl @ lat), "內": -side * (dl @ lat), "上": dl @ up, "下": -dl @ up}
    return max(c, key=c.get)
NAT = {"LeftUpLeg": ("前", "外"), "RightUpLeg": ("前", "外"), "LeftLeg": ("後",), "RightLeg": ("後",),
       "LeftArm": ("前", "外", "上"), "RightArm": ("前", "外", "上"), "LeftForeArm": ("前", "上"), "RightForeArm": ("前", "上"),
       "Spine": ("前",), "Spine1": ("前",), "Spine2": ("前",), "Neck": ("前",), "Head": ("前",),
       "LeftShoulder": ("上",), "RightShoulder": ("上",), "LeftFoot": ("上", "前"), "RightFoot": ("上", "前"),
       "LeftHand": None, "RightHand": None, "LeftToeBase": ("上",), "RightToeBase": ("上",)}
LAB = {"前": "往前", "後": "往後", "外": "往外", "內": "往內", "上": "往上", "下": "往下"}
out = {}
for n in nm[1:]:
    b = nm.index(n); row = {}
    for md in ("noclamp", "clamp", "fade_v2"):
        cur = D["res"][md][n]["curves"]; best = None
        for strict in (True, False):                     # no natural direction among the 4 tested -> take all
          if best is not None: break
          for key, c in cur.items():
            mv = motion(b, key[:-1], 1 if key[-1] == "+" else -1)
            if strict and NAT[n] is not None and mv not in NAT[n]: continue
            on = {th: next((A[i] for i, x in enumerate(c) if x >= th), None) for th in (1, 5)}
            peak = max(c)
            cand = (on[5] if on[5] is not None else 999, key, mv, on, peak)
            if best is None or cand[0] < best[0]: best = cand
        row[md] = dict(dir=LAB[best[2]], key=best[1], onset1=best[3][1], onset5=best[3][5], peak=best[4]) if best else None
    out[n] = row
json.dump(out, open(f"{OUT}/joint_onset_natural.json", "w"), ensure_ascii=False, indent=1)
for n, r in out.items():
    s = " | ".join(f"{md}: {r[md]['dir']} 起{r[md]['onset1']}°/≥5顆{r[md]['onset5']}° 峰{r[md]['peak']}" for md in ("noclamp", "clamp", "fade_v2"))
    print(f"{CN[n]:5s} {s}")
