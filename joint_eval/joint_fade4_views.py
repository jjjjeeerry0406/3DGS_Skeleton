"""2026-12-17: renders for the user's Unreal findings (outer-thigh holes, dots under the arm):
none / all 4 cm smooth (= Unreal test) / all 4 cm hard cut / limb-clean weights + foreign-only 2.5 cm hard cut."""
import sys
sys.argv = sys.argv[:1]
from joint_fix import *
from plyfile import PlyElement
m = load(SRC["clamp"]); nm, par = m["names"], m["par"]; I, W0 = m["I"], m["W"]; n = len(I); Xh = np.c_[m["X"], np.ones(n)]
part = lambda b: "arm" if ("Arm" in nm[b] or "Hand" in nm[b]) else ("leg" if ("Leg" in nm[b] or "Foot" in nm[b] or "Toe" in nm[b]) else "torso")
P = np.array([part(b) for b in range(len(nm))])
def adjmask(W):
    dom = I[np.arange(n), W.argmax(1)]; ch = {b: {i for i, p in enumerate(par) if p == b} for b in range(len(nm))}
    a = np.zeros_like(W, bool)
    for k in range(4):
        b = I[:, k]; a[:, k] = (b == dom) | (b == par[dom]) | np.array([bb in ch[d] for bb, d in zip(b, dom)])
    return a, dom
_, dom0 = adjmask(W0); Wc = W0.copy(); cross = (P[I] != P[dom0][:, None]) & (P[I] != "torso") & (P[dom0][:, None] != "torso")
Wc[cross] = 0; Wc /= Wc.sum(1, keepdims=True)
def pose_fade(G, W, mode):
    mm = dict(m); mm["W"] = W; Xp, covp = deform(mm, G, "lbs")
    if mode == "none": return Xp, covp, np.ones(n)
    a, _ = adjmask(W); d = np.linalg.norm(np.einsum("nkij,nj->nki", G[I][:, :, :3, :], Xh) - Xp[:, None], axis=2)
    if mode.startswith("all"): f = np.exp(-((W * d).sum(1) / 0.04) ** 2)
    else: f = np.exp(-((np.where(a, 0, W) * d).sum(1) / 0.025) ** 2)
    if mode.endswith("cut"): f = np.where(f < 0.5, 0.0, 1.0)
    return Xp, covp, f
F = ImageFont.truetype("/mnt/c/Windows/Fonts/msjhbd.ttc", 22); S = 400; up, lat, fwd = frame(m)
VS = (("none", W0, "不淡化"), ("all", W0, "全部淡化 4cm 漸變（Unreal 測試版）"), ("allcut", W0, "全部淡化 4cm 硬切"),
      ("frgncut", Wc, "清手腳互滲權重＋只淡化外來部位硬切"))
# pose: both legs/hip: left thigh up 90 (kick); arms: left arm forward 90
ix = {k: i for i, k in enumerate(nm)}
def mkG(b, axis, deg):
    G = np.tile(np.eye(4), (len(nm), 1, 1)); H = m["heads"]
    sub = [b]; ch = True
    while ch:
        ch = False
        for i, p in enumerate(par):
            if p in sub and i not in sub: sub.append(i); ch = True
    R = rot(axis, deg); T = np.eye(4); T[:3, :3] = R; T[:3, 3] = H[b] - R @ H[b]; G[sub] = T; return G
cases = []
for b, tag, G, sub in tests(m):
    if (nm[b], tag) in (("LeftUpLeg", "fwd+90"), ("RightUpLeg", "fwd-90"), ("LeftArm", "fwd+90")): cases.append((nm[b], tag, G))
sheet = Image.new("RGB", (S * len(VS), (S + 36) * 2 * len(cases)), (30, 30, 34)); d = ImageDraw.Draw(sheet); row = 0
for bn, tag, G in cases:
    j = m["heads"][ix[bn]]; off = j - m["heads"][0]; off -= (off @ up) * up
    side = (lat if off @ lat > 0 else -lat)
    views = ((side, "外側"), (-fwd if "Arm" in bn else (side + fwd) / np.linalg.norm(side + fwd), "後方" if "Arm" in bn else "斜前方"))
    for vax, vlab in views:
        for c, (mode, W, lab) in enumerate(VS):
            Xp, covp, f = pose_fade(G, W, mode); ply = f"{OUT}/tmp_fade4.ply"
            write_posed(m, Xp, covp, ply); pv = PlyData.read(ply).elements[0].data.copy()
            op = np.clip(m["op"] * f, 1e-5, 0.9999); pv["opacity"] = np.log(op / (1 - op)).astype(np.float32)
            PlyData([PlyElement.describe(pv, "vertex")]).write(ply)
            cc = j - (0.15 * up if "Leg" in bn else 0)
            im = render(ply, cc + 1.0 * vax, cc, up, size=S, f=520); x, y = c * S, row * (S + 36); sheet.paste(im, (x, y + 36))
            d.text((x + 6, y + 6), f"{CN[bn]}{tag.replace('fwd','前')}°{vlab}・{lab}", font=F, fill=(240, 240, 240))
        row += 1
sheet.save(f"{OUT}/joint_fade4.jpg", quality=88); print("ok")
