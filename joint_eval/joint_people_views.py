"""2026-12-18: (1) same joint + angle for the 4 people (capture pose comparison), (2) feng angle sequences.
Red = new protruding splats (joint_onset.py rule). Production clamp exports."""
import json, sys
sys.argv = sys.argv[:1]
exec(open("joint_onset_people.py").read().split("out = {}")[0])   # PEOPLE, patched segments, imports
F = ImageFont.truetype("/mnt/c/Windows/Fonts/msjhbd.ttc", 22)
J = json.load(open(f"{OUT}/joint_onset_people.json"))["people"]
NAME = {"ashin": "阿信", "feng": "鳳小岳", "snowbaby": "蔡瑞雪", "child": "小孩"}
MODELS = {}
def tile(who, n, ang, key, S=330):
    m = MODELS.setdefault(who, load(PEOPLE[who])); nm, par = m["names"], m["par"]; b = nm.index(n); segs = segments(m); I, W = m["I"], m["W"]
    up, lat, fwd = frame(m); H = m["heads"]; ctr = H[0]
    G0 = np.tile(np.eye(4), (len(nm), 1, 1)); o_rest = prot(segs, G0, m["X"], m["cov"])
    a = {"lat": lat, "fwd": fwd, "up": up}[key[:-1]]; sg = 1 if key[-1] == "+" else -1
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
    Rm = rot(a, sg * ang); G = np.tile(np.eye(4), (len(nm), 1, 1))
    T = np.eye(4); T[:3, :3] = Rm; T[:3, 3] = H[b] - Rm @ H[b]; G[sub] = T
    Xp, covp = deform(m, G, "lbs"); op_ = prot(segs, G, Xp, covp); fl = sel & (op_ > 0.02) & (op_ - o_rest > 0.01)
    ply = f"{OUT}/tmp_people_view.ply"; write_posed(m, Xp, covp, ply)
    v = PlyData.read(ply).elements[0].data.copy()
    v["f_dc_0"][fl] = 0.5 / 0.28209479; v["f_dc_1"][fl] = -0.5 / 0.28209479; v["f_dc_2"][fl] = -0.5 / 0.28209479
    for p in v.dtype.names:
        if p.startswith("f_rest_"): v[p][fl] = 0
    PlyData([PlyElement.describe(v, "vertex")]).write(ply)
    ce = H[b] + 0.5 * (Rm @ (segs[b][1] - H[b]))
    return render(ply, ce + 1.1 * ax, ce, up if abs(ax @ up) < 0.9 else fwd, size=S, f=520), int(fl.sum())
def sheet(rows, path, S=330):
    im_s = Image.new("RGB", (S * 4, (S + 34) * len(rows)), (30, 30, 34)); d = ImageDraw.Draw(im_s)
    for r, row in enumerate(rows):
        for c, (who, n, ang, key, lab) in enumerate(row):
            img, k = tile(who, n, ang, key, S); x, y = c * S, r * (S + 34); im_s.paste(img, (x, y + 34))
            d.text((x + 8, y + 5), f"{lab} 突出 {k}", font=F, fill=(255, 110, 110) if k >= 5 else (255, 200, 120) if k else (230, 230, 230))
        print(path, r, flush=True)
    im_s.save(path, quality=90)
ORD = ["ashin", "feng", "snowbaby", "child"]
def key_of(who, n, want):   # the tested direction that makes the wanted motion for this person
    return J[who]["joints"][n]["key"] if J[who]["joints"][n]["dir"] == want else J["ashin"]["joints"][n]["key"]
cmp_rows = []
for n, want, ang, lab in (("LeftArm", "外", 45, "左肩往外 45°"), ("LeftShoulder", "上", 30, "左鎖骨往上 30°"), ("RightUpLeg", "外", 30, "右髖往外 30°")):
    cmp_rows.append([(w, n, ang, key_of(w, n, want), f"{NAME[w]} {lab}") for w in ORD])
sheet(cmp_rows, f"{OUT}/joint_people_cmp.jpg")
fr = []
for n, lab, angs in (("LeftShoulder", "左鎖骨往上", [0, 10, 20, 45]), ("LeftArm", "左肩往外", [0, 15, 20, 60]),
                     ("RightUpLeg", "右髖往外", [0, 10, 30, 60]), ("Spine1", "中腰往前", [0, 10, 45, 90])):
    fr.append([("feng", n, a, J["feng"]["joints"][n]["key"], f"鳳小岳{lab} {a}°") for a in angs])
sheet(fr, f"{OUT}/joint_feng_onset.jpg")
print("ok")
