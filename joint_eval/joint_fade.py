"""2026-12-17: runtime (per-frame, would live in the Unreal plugin) fix: per splat, how far apart do its bones want to put it?
   spread = sum_k w_k * |G_bk x - M x|   (0 for a single bone; large in armpit / crotch webbing)
 variants on the clamp export:  shrink = scale * clip(1 - spread/S0, 0.25, 1);  fade = opacity * exp(-(spread/F0)^2)
 counts new protruding (posed opacity > 0.3) + renders the worst shoulder / elbow / hip bends."""
import os, sys
sys.argv = sys.argv[:1]
from joint_fix import *
from plyfile import PlyElement
S0, F0 = float(os.environ.get("S0", 0.06)), float(os.environ.get("F0", 0.04))
m = load(SRC["clamp"]); nm, par = m["names"], m["par"]; segs = segments(m); I, W0 = m["I"], m["W"]
G0 = np.tile(np.eye(4), (len(nm), 1, 1)); rest = prot(segs, G0, m["X"], m["cov"]) > 0.02
def apply(G, how):
    Xp, covp = deform(m, G, "lbs"); Xh = np.c_[m["X"], np.ones(len(I))]
    per = np.einsum("nkij,nj->nki", G[I][:, :, :3, :], Xh)                  # (n,4,3) each bone's opinion
    spread = (W0 * np.linalg.norm(per - Xp[:, None], axis=2)).sum(1); op = m["op"].copy()
    if how == "shrink": f = np.clip(1 - spread / S0, 0.25, 1); covp = covp * (f ** 2)[:, None, None]
    if how == "fade": op = op * np.exp(-(spread / F0) ** 2)
    return Xp, covp, op, spread
res = {}; worst = {}
for b, tag, G, sub in tests(m):
    grp = list(sub) + [par[b]]; w = sum(np.where(I == g, W0, 0).sum(1) for g in grp)
    sel0 = (w >= 0.5) & (np.linalg.norm(m["X"] - m["heads"][b], axis=1) < 0.25) & (m["op"] > 0.3)
    for how in ("base", "shrink", "fade"):
        Xp, covp, op, sp = apply(G, how); fl = sel0 & (op > 0.3) & (prot(segs, G, Xp, covp) > 0.02) & ~rest
        res.setdefault(how, {}).setdefault(nm[b], 0); res[how][nm[b]] += int(fl.sum())
        if how == "base" and fl.sum() > worst.get(nm[b], ("", -1))[1]: worst[nm[b]] = (tag, int(fl.sum()))
for how, r in res.items(): print(how, sum(r.values()), {CN[k]: v for k, v in r.items() if v})
F = ImageFont.truetype("/mnt/c/Windows/Fonts/msjhbd.ttc", 24); S = 420; up, lat, fwd = frame(m); ctr = m["heads"][0]
SHOW = ("LeftArm", "RightArm", "RightForeArm", "LeftUpLeg"); VS = (("base", "正式版"), ("shrink", "拉扯大就縮小"), ("fade", "拉扯大就淡化"))
for red in (True, False):
    sheet = Image.new("RGB", (S * 3, (S + 40) * len(SHOW)), (30, 30, 34)); d = ImageDraw.Draw(sheet)
    for r_i, n in enumerate(SHOW):
        b = nm.index(n)
        for bb, tag, G, sub in tests(m):
            if bb == b and tag == worst[n][0]: break
        grp = list(sub) + [par[b]]; w = sum(np.where(I == g, W0, 0).sum(1) for g in grp)
        sel0 = (w >= 0.5) & (np.linalg.norm(m["X"] - m["heads"][b], axis=1) < 0.25) & (m["op"] > 0.3)
        for c_i, (how, lab) in enumerate(VS):
            Xp, covp, op, sp = apply(G, how); fl = sel0 & (op > 0.3) & (prot(segs, G, Xp, covp) > 0.02) & ~rest
            ply = f"{OUT}/tmp_fade.ply"; write_posed(m, Xp, covp, ply); pv = PlyData.read(ply).elements[0].data.copy()
            pv["opacity"] = np.log(np.clip(op, 1e-5, 0.9999) / (1 - np.clip(op, 1e-5, 0.9999))).astype(np.float32)
            if red:
                pv["f_dc_0"][fl] = 0.5 / 0.28209479; pv["f_dc_1"][fl] = -0.5 / 0.28209479; pv["f_dc_2"][fl] = -0.5 / 0.28209479
                for p in pv.dtype.names:
                    if p.startswith("f_rest_"): pv[p][fl] = 0
            PlyData([PlyElement.describe(pv, "vertex")]).write(ply)
            ax = {"lat": lat, "fwd": fwd, "up": up}[tag[:3] if tag[:2] != "up" else "up"]
            j = m["heads"][b]; off = j - ctr; off -= (off @ up) * up
            if ax @ off < 0: ax = -ax
            im = render(ply, j + 0.95 * ax, j, up, size=S, f=650); x, y = c_i * S, r_i * (S + 40); sheet.paste(im, (x, y + 40))
            d.text((x + 8, y + 6), f"{CN[n]} {tag.replace('lat','側').replace('fwd','前')}°・{lab}" + (f"　突出 {int(fl.sum())}" if red else ""), font=F, fill=(240, 240, 240))
    sheet.save(f"{OUT}/joint_fade_{'red' if red else 'plain'}.jpg", quality=88)
print("ok")
