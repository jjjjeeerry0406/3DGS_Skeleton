"""2026-12-18: pictures for the onset-angle slide. Each main joint bent along its natural motion (direction from
joint_onset_natural.json, clamp model) at 0 deg / onset (>=1) / >=5 splats / a larger angle; red = new protruding splats
(same rule as joint_onset.py: 2-sigma end > 2 cm outside all capsules and >= 1 cm further out than at rest)."""
import json, sys
sys.argv = sys.argv[:1]
from joint_all import *
F = ImageFont.truetype("/mnt/c/Windows/Fonts/msjhbd.ttc", 22)
NAT = json.load(open(f"{OUT}/joint_onset_natural.json"))
SHEETS = {"upper": [("Spine2", "clamp", [0, 15, 45, 70]), ("LeftShoulder", "clamp", [0, 15, 25, 45]),
                    ("LeftArm", "clamp", [0, 20, 35, 90]), ("LeftHand", "clamp", [0, 25, 35, 60])],
          "lower": [("LeftUpLeg", "clamp", [0, 30, 40, 60]), ("RightUpLeg", "clamp", [0, 15, 20, 45]),
                    ("LeftLeg", "noclamp", [0, 30, 45, 90]), ("LeftLeg", "clamp", [0, 30, 90, 150])]}
MODEL = {k: load(SRC[k]) for k in ("noclamp", "clamp")}
S = 330
for sheet, rows in SHEETS.items():
    im_s = Image.new("RGB", (S * 4, (S + 34) * len(rows)), (30, 30, 34)); d = ImageDraw.Draw(im_s)
    for r, (n, md, angs) in enumerate(rows):
        m = MODEL[md]; nm, par = m["names"], m["par"]; b = nm.index(n); segs = segments(m); I, W = m["I"], m["W"]
        up, lat, fwd = frame(m); H = m["heads"]; ctr = H[0]
        G0 = np.tile(np.eye(4), (len(nm), 1, 1)); o_rest = prot(segs, G0, m["X"], m["cov"])
        key = NAT[n]["clamp"]["key"]; a = {"lat": lat, "fwd": fwd, "up": up}[key[:-1]]; sg = 1 if key[-1] == "+" else -1
        sub = [b]; chg = True
        while chg:
            chg = False
            for i, p in enumerate(par):
                if p in sub and i not in sub: sub.append(i); chg = True
        w = sum(np.where(I == g, W, 0).sum(1) for g in sub + [par[b]])
        sel = (m["op"] > 0.3) & (w >= 0.5) & (np.linalg.norm(m["X"] - H[b], axis=1) < 0.25) & ~(o_rest > 0.02)
        ax = a.copy(); off = H[b] - ctr; off -= (off @ up) * up
        if ax @ off < 0: ax = -ax
        if abs(ax @ up) > 0.9: ax = fwd
        for c, ang in enumerate(angs):
            Rm = rot(a, sg * ang); G = np.tile(np.eye(4), (len(nm), 1, 1))
            T = np.eye(4); T[:3, :3] = Rm; T[:3, 3] = H[b] - Rm @ H[b]; G[sub] = T
            Xp, covp = deform(m, G, "lbs"); op_ = prot(segs, G, Xp, covp)
            fl = sel & (op_ > 0.02) & (op_ - o_rest > 0.01)
            ply = f"{OUT}/tmp_onset_view.ply"; write_posed(m, Xp, covp, ply)
            v = PlyData.read(ply).elements[0].data.copy()
            v["f_dc_0"][fl] = 0.5 / 0.28209479; v["f_dc_1"][fl] = -0.5 / 0.28209479; v["f_dc_2"][fl] = -0.5 / 0.28209479
            for p in v.dtype.names:
                if p.startswith("f_rest_"): v[p][fl] = 0
            PlyData([PlyElement.describe(v, "vertex")]).write(ply)
            ce = H[b] + 0.5 * (Rm @ (segs[b][1] - H[b]))   # middle of the bent bone
            img = render(ply, ce + 1.1 * ax, ce, up if abs(ax @ up) < 0.9 else fwd, size=S, f=520)
            x, y = c * S, r * (S + 34); im_s.paste(img, (x, y + 34)); k = int(fl.sum())
            lab = f"{CN[n]}{NAT[n]['clamp']['dir']} {ang}°" + ("不截短" if md == "noclamp" else "")
            d.text((x + 8, y + 5), f"{lab} 突出 {k}", font=F, fill=(255, 110, 110) if k >= 5 else (255, 200, 120) if k else (230, 230, 230))
        print(sheet, n, md, flush=True)
    im_s.save(f"{OUT}/joint_onset_{sheet}.jpg", quality=90)
print("ok")
