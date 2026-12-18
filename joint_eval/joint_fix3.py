"""2026-12-17: are the remaining protruding splats (shoulder / hip) hidden at rest?  Render the REST pose with them red
(front / side / back) and report their size vs the rest of the body."""
import sys
sys.argv = sys.argv[:1]
from joint_all import *
from plyfile import PlyElement
m = load(SRC["clamp"]); nm, par = m["names"], m["par"]; segs = segments(m); I, W0 = m["I"], m["W"]
G0 = np.tile(np.eye(4), (len(nm), 1, 1)); rest = prot(segs, G0, m["X"], m["cov"]) > 0.02
FL = np.zeros(len(I), bool); per = {}
for b, tag, G, sub in tests(m):
    if nm[b] not in ("LeftArm", "RightArm", "LeftUpLeg", "RightUpLeg", "LeftForeArm", "RightForeArm", "LeftShoulder", "RightShoulder"): continue
    grp = list(sub) + [par[b]]; w = sum(np.where(I == g, W0, 0).sum(1) for g in grp)
    sel = (m["op"] > 0.3) & (w >= 0.5) & (np.linalg.norm(m["X"] - m["heads"][b], axis=1) < 0.25)
    Xp, covp = deform(m, G, "lbs"); fl = sel & (prot(segs, G, Xp, covp) > 0.02) & ~rest; FL |= fl; per[nm[b]] = per.get(nm[b], 0) + 0
ev = np.linalg.eigvalsh(m["cov"]); L = 2 * np.sqrt(ev[:, 2]) * 100; ok = m["op"] > 0.3
print("unique flagged", FL.sum(), "long-axis 2sigma cm median flagged %.1f vs body %.1f; p90 %.1f vs %.1f" % (
    np.median(L[FL]), np.median(L[ok]), np.percentile(L[FL], 90), np.percentile(L[ok], 90)))
print("opacity median flagged %.2f vs body %.2f" % (np.median(m["op"][FL]), np.median(m["op"][ok])))
# distance to nearest OTHER limb capsule: arm splats near torso = in the armpit / arm-torso contact zone
ply = f"{OUT}/tmp_rest_red.ply"; write_posed(m, m["X"], m["cov"], ply); pv = PlyData.read(ply).elements[0].data.copy()
pv["f_dc_0"][FL] = 0.5 / 0.28209479; pv["f_dc_1"][FL] = -0.5 / 0.28209479; pv["f_dc_2"][FL] = -0.5 / 0.28209479
for p in pv.dtype.names:
    if p.startswith("f_rest_"): pv[p][FL] = 0
PlyData([PlyElement.describe(pv, "vertex")]).write(ply)
# x-ray: only flagged splats + faint body
pv2 = pv.copy(); pv2["opacity"][~FL] = -3.0; PlyData([PlyElement.describe(pv2, "vertex")]).write(f"{OUT}/tmp_rest_xray.ply")
up, lat, fwd = frame(m); c = m["heads"][nm.index("Spine1")]
F = ImageFont.truetype("/mnt/c/Windows/Fonts/msjhbd.ttc", 26); S = 560
views = (("正面", fwd), ("側面", -lat), ("背面", -fwd))
sheet = Image.new("RGB", (S * 3, (S + 40) * 2), (30, 30, 34)); d = ImageDraw.Draw(sheet)
for r, (path, lab0) in enumerate(((ply, "靜止姿勢"), (f"{OUT}/tmp_rest_xray.ply", "透視（身體淡化）"))):
    for i, (lab, ax) in enumerate(views):
        im = render(path, c + 2.6 * ax, c, up, size=S, f=600); sheet.paste(im, (i * S, r * (S + 40) + 40))
        d.text((i * S + 8, r * (S + 40) + 6), f"{lab0}・{lab}", font=F, fill=(240, 240, 240))
sheet.save(f"{OUT}/joint_rest_hidden.jpg", quality=88); print("ok")
