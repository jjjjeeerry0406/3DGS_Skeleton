"""2026-12-17: render worst bend direction of every joint (from joint_all.json), red = newly protruding; noclamp vs clamp."""
import json, sys
sys.argv = sys.argv[:1]
from joint_all import *
F = ImageFont.truetype("/mnt/c/Windows/Fonts/msjhbd.ttc", 24)
res = json.load(open(f"{OUT}/joint_all.json"))
data = {k: load(p) for k, p in SRC.items()}
S = 420; tiles = {k: [] for k in data}
for mode, m in data.items():
    segs = segments(m); I, W = m["I"], m["W"]; G0 = np.tile(np.eye(4), (len(m["names"]), 1, 1))
    rest = prot(segs, G0, m["X"], m["cov"]) > 0.02; up, lat, fwd = frame(m); ctr = m["heads"][0]
    for b, tag, G, sub in tests(m):
        n = m["names"][b]; r = res[n]["noclamp"]; worst = max(r, key=lambda t: (r[t]["new"], -list(r).index(t)))
        if tag != worst: continue
        grp = list(sub) + [m["par"][b]]; w = sum(np.where(I == g, W, 0).sum(1) for g in grp)
        sel = (m["op"] > 0.3) & (w >= 0.5) & (np.linalg.norm(m["X"] - m["heads"][b], axis=1) < 0.25)
        Xp, covp = deform(m, G, "lbs"); fl = sel & (prot(segs, G, Xp, covp) > 0.02) & ~rest
        ply = f"{OUT}/tmp_all_{mode}.ply"; write_posed(m, Xp, covp, ply)
        v = PlyData.read(ply).elements[0].data.copy()
        v["f_dc_0"][fl] = 0.5 / 0.28209479; v["f_dc_1"][fl] = -0.5 / 0.28209479; v["f_dc_2"][fl] = -0.5 / 0.28209479
        for p in v.dtype.names:
            if p.startswith("f_rest_"): v[p][fl] = 0
        PlyData([PlyElement.describe(v, "vertex")]).write(ply)
        ax = {"lat": lat, "fwd": fwd, "up": up}[tag[:3] if tag[:2] != "up" else "up"]
        j = m["heads"][b]; off = j - ctr; off -= (off @ up) * up
        if ax @ off < 0: ax = -ax
        if abs(ax @ up) > 0.9: ax = fwd                      # looking from above/below is useless; use front
        c = j + 0.06 * (G[sub[-1]][:3, :3] @ segs[b][1] + G[sub[-1]][:3, 3] - j) / max(1e-6, np.linalg.norm(segs[b][1] - j))
        upv = up if abs(ax @ up) < 0.9 else fwd
        im = render(ply, c + 0.95 * ax, c, upv, size=S, f=700)
        tiles[mode].append((f"{CN[n]} {tag.replace('lat','側').replace('fwd','前').replace('up','上')}°", im, int(fl.sum())))
    print(mode, len(tiles[mode]), flush=True)
cols = 7; rows = 3
for mode, ts in tiles.items():
    sheet = Image.new("RGB", (S * cols, (S + 40) * rows), (30, 30, 34)); d = ImageDraw.Draw(sheet)
    for i, (lab, im, k) in enumerate(ts):
        x, y = (i % cols) * S, (i // cols) * (S + 40)
        sheet.paste(im, (x, y + 40)); d.text((x + 8, y + 6), f"{lab}　新突出 {k}", font=F, fill=(255, 120, 120) if k >= 5 else (230, 230, 230))
    sheet.save(f"{OUT}/joint_all_{mode}.jpg", quality=88)
print("ok")
