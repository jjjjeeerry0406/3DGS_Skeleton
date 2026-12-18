"""2026-12-17 (after the user saw the Unreal test): fade-all opens holes on the OUTER THIGH (hip flex) and leaves dots under
the arm.  Outer thigh: weights Hips + UpLeg are parent/child -> real skin stretched over the hip, must stay.
Armpit / crotch: weight from a NON-adjacent part (arm <- Spine1/2, thigh <- other thigh) -> 'webbing' in the air.
Variants: all  = spread over all bones (current Unreal test, F0 4 cm)
          frgn = spread only from bones not adjacent to the dominant bone (self / parent / children), F0 = 4 / 2.5 / 1.5 cm
Metrics per variant: new protruding (all-joint test), splats faded below half that are dominated by a leg bone during
hip bends (= thigh holes), and the same for arm bones near the armpit.  Renders hip flex side + shoulder raise."""
import os, sys
sys.argv = sys.argv[:1]
from joint_fix import *
from plyfile import PlyElement
m = load(SRC["clamp"]); nm, par = m["names"], m["par"]; segs = segments(m); I, W0 = m["I"], m["W"]; n = len(I)
G0 = np.tile(np.eye(4), (len(nm), 1, 1)); rest = prot(segs, G0, m["X"], m["cov"]) > 0.02; Xh = np.c_[m["X"], np.ones(n)]
dom = I[np.arange(n), W0.argmax(1)]; ch = {b: {i for i, p in enumerate(par) if p == b} for b in range(len(nm))}
adj = np.zeros_like(W0, bool)
for k in range(4):
    b = I[:, k]; adj[:, k] = (b == dom) | (b == par[dom]) | np.array([bb in ch[d] for bb, d in zip(b, dom)])
LEG = {nm.index(x) for x in nm if "Leg" in x or "Foot" in x or "Toe" in x}
def apply(G, how, F0):
    Xp, covp = deform(m, G, "lbs"); pb = np.einsum("nkij,nj->nki", G[I][:, :, :3, :], Xh)
    d = np.linalg.norm(pb - Xp[:, None], axis=2)
    sp = (W0 * d).sum(1) if how == "all" else (np.where(adj, 0, W0) * d).sum(1)
    return Xp, covp, np.exp(-(sp / F0) ** 2)
VARS = (("all", 0.04), ("frgn", 0.04), ("frgn", 0.025), ("frgn", 0.015))
res = {}
for b, tag, G, sub in tests(m):
    grp = list(sub) + [par[b]]; w = sum(np.where(I == g, W0, 0).sum(1) for g in grp)
    sel0 = (w >= 0.5) & (np.linalg.norm(m["X"] - m["heads"][b], axis=1) < 0.25) & (m["op"] > 0.3)
    for how, F0 in VARS:
        Xp, covp, f = apply(G, how, F0); fl = sel0 & (m["op"] * f > 0.3) & (prot(segs, G, Xp, covp) > 0.02) & ~rest
        faded = (m["op"] > 0.3) & (f < 0.5)
        r = res.setdefault((how, F0), dict(prot=0, leg_faded_hipbend=0, faded=0))
        r["prot"] += int(fl.sum()); r["faded"] += int(faded.sum())
        if nm[b] in ("LeftUpLeg", "RightUpLeg"): r["leg_faded_hipbend"] += int((faded & np.isin(dom, list(LEG))).sum())
print("base protruding 206 (no fade)")
for k, r in res.items(): print(k, r, flush=True)
# renders: worst hip flex (side, outer thigh) + worst shoulder raise; plain colours
F = ImageFont.truetype("/mnt/c/Windows/Fonts/msjhbd.ttc", 24); S = 420; up, lat, fwd = frame(m); ctr = m["heads"][0]
SHOW = (("LeftUpLeg", "fwd+90"), ("LeftArm", "fwd+90"), ("RightArm", "fwd-90"))
VS = (("none", 1e9, "不淡化"), ("all", 0.04, "全部淡化 4cm（Unreal 測試版）"), ("frgn", 0.025, "只算外來部位 2.5cm"))
sheet = Image.new("RGB", (S * 3, (S + 40) * len(SHOW)), (30, 30, 34)); d = ImageDraw.Draw(sheet)
for r_i, (bn, tg) in enumerate(SHOW):
    b = nm.index(bn)
    for bb, tag, G, sub in tests(m):
        if bb == b and tag == tg: break
    for c_i, (how, F0, lab) in enumerate(VS):
        Xp, covp, f = apply(G, "all" if how == "none" else how, F0)
        ply = f"{OUT}/tmp_fade2.ply"; write_posed(m, Xp, covp, ply); pv = PlyData.read(ply).elements[0].data.copy()
        op = np.clip(m["op"] * f, 1e-5, 0.9999); pv["opacity"] = np.log(op / (1 - op)).astype(np.float32)
        PlyData([PlyElement.describe(pv, "vertex")]).write(ply)
        ax = {"lat": lat, "fwd": fwd}[tag[:3]]; j = m["heads"][b]; off = j - ctr; off -= (off @ up) * up
        if bn.endswith("UpLeg"): ax = -lat if off @ lat < 0 else lat          # outer side of the thigh
        elif ax @ off < 0: ax = -ax
        cc = j - 0.12 * up if bn.endswith("UpLeg") else j
        im = render(ply, cc + 1.0 * ax, cc, up, size=S, f=600); x, y = c_i * S, r_i * (S + 40); sheet.paste(im, (x, y + 40))
        d.text((x + 8, y + 6), f"{CN[bn]} {tag.replace('fwd','前')}°・{lab}", font=F, fill=(240, 240, 240))
sheet.save(f"{OUT}/joint_fade2.jpg", quality=88); print("ok")
