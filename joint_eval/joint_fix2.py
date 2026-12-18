"""2026-12-17: more weight variants on top of joint_fix.py: kNN-smoothed weights (wider, smoother blend) and mild sharpening,
plus renders of base / sharp / smooth for the worst shoulder, elbow, hip, clavicle bends (red = new protruding)."""
import json, sys
sys.argv = sys.argv[:1]
from joint_fix import *
from plyfile import PlyElement
m = load(SRC["clamp"]); nm, par = m["names"], m["par"]; segs = segments(m); I, W0 = m["I"], m["W"]; nb = len(nm)
G0 = np.tile(np.eye(4), (nb, 1, 1)); rest = prot(segs, G0, m["X"], m["cov"]) > 0.02
Wd0 = np.zeros((len(I), nb)); np.add.at(Wd0, (np.repeat(np.arange(len(I)), 4), I.ravel()), W0.ravel())
allp = neighbour_pairs(m["X"], np.ones(len(I), bool), k=8, rmax=0.04)
def smooth(Wd, it):
    deg = np.bincount(allp[:, 0], minlength=len(Wd)).astype(float)[:, None]
    for _ in range(it):
        acc = np.zeros_like(Wd); np.add.at(acc, allp[:, 0], Wd[allp[:, 1]])
        Wd = np.where(deg > 0, 0.5 * Wd + 0.5 * acc / np.maximum(deg, 1), Wd)
    return Wd / Wd.sum(1, keepdims=True)
def dense_from(Iv, Wv):
    D = np.zeros((len(Iv), nb)); np.add.at(D, (np.repeat(np.arange(len(Iv)), 4), Iv.ravel()), Wv.ravel()); return D
def deform_dense(Wd, G):
    M = np.einsum("nb,bij->nij", Wd, G); A = M[:, :3, :3]
    return np.einsum("nij,nj->ni", A, m["X"]) + M[:, :3, 3], A @ m["cov"] @ np.transpose(A, (0, 2, 1))
pairs = neighbour_pairs(m["X"], m["op"] > 0.3); d0 = np.linalg.norm(m["X"][pairs[:, 0]] - m["X"][pairs[:, 1]], axis=1)
VAR = {"base": Wd0, "sharp2": dense_from(I, sharpen(W0, 2)), "sharp3": dense_from(I, sharpen(W0, 3)),
       "smooth5": smooth(Wd0, 5), "smooth20": smooth(Wd0, 20)}
res = {v: {} for v in VAR}; worst = {}
for b, tag, G, sub in tests(m):
    grp = list(sub) + [par[b]]; w = sum(np.where(I == g, W0, 0).sum(1) for g in grp)
    sel = (m["op"] > 0.3) & (w >= 0.5) & (np.linalg.norm(m["X"] - m["heads"][b], axis=1) < 0.25)
    near = np.linalg.norm(m["X"][pairs[:, 0]] - m["heads"][b], axis=1) < 0.25
    for v, Wd in VAR.items():
        Xp, covp = deform_dense(Wd, G); fl = sel & (prot(segs, G, Xp, covp) > 0.02) & ~rest
        tear = near & (np.linalg.norm(Xp[pairs[:, 0]] - Xp[pairs[:, 1]], axis=1) - d0 > 0.03)
        r = res[v].setdefault(nm[b], dict(new=0, tear=0)); r["new"] += int(fl.sum()); r["tear"] += int(tear.sum())
        if v == "base":
            if fl.sum() > worst.get(nm[b], (None, -1))[1]: worst[nm[b]] = (tag, int(fl.sum()))
tot = {v: [sum(r["new"] for r in res[v].values()), sum(r["tear"] for r in res[v].values())] for v in VAR}
print("total new/tear", tot)
for n in ("LeftShoulder", "LeftArm", "RightArm", "LeftForeArm", "RightForeArm", "LeftUpLeg", "RightUpLeg"):
    print(CN[n], "  ".join(f"{v} {res[v][n]['new']}/{res[v][n]['tear']}" for v in VAR))
json.dump(dict(res=res, tot=tot), open(f"{OUT}/joint_fix2.json", "w"), ensure_ascii=False, indent=1)
# renders
F = ImageFont.truetype("/mnt/c/Windows/Fonts/msjhbd.ttc", 24); S = 420
up, lat, fwd = frame(m); ctr = m["heads"][0]
SHOW = ("LeftArm", "RightArm", "RightForeArm", "LeftUpLeg"); VS = (("base", "正式版權重"), ("sharp3", "權重銳化 w³"), ("smooth20", "權重平滑 20 次"))
sheet = Image.new("RGB", (S * len(VS), (S + 40) * len(SHOW)), (30, 30, 34)); d = ImageDraw.Draw(sheet)
for r_i, n in enumerate(SHOW):
    b = nm.index(n)
    for bb, tag, G, sub in tests(m):
        if bb == b and tag == worst[n][0]: break
    grp = list(sub) + [par[b]]; w = sum(np.where(I == g, W0, 0).sum(1) for g in grp)
    sel = (m["op"] > 0.3) & (w >= 0.5) & (np.linalg.norm(m["X"] - m["heads"][b], axis=1) < 0.25)
    for c_i, (v, lab) in enumerate(VS):
        Xp, covp = deform_dense(VAR[v], G); fl = sel & (prot(segs, G, Xp, covp) > 0.02) & ~rest
        ply = f"{OUT}/tmp_fix.ply"; write_posed(m, Xp, covp, ply); pv = PlyData.read(ply).elements[0].data.copy()
        pv["f_dc_0"][fl] = 0.5 / 0.28209479; pv["f_dc_1"][fl] = -0.5 / 0.28209479; pv["f_dc_2"][fl] = -0.5 / 0.28209479
        for p in pv.dtype.names:
            if p.startswith("f_rest_"): pv[p][fl] = 0
        PlyData([PlyElement.describe(pv, "vertex")]).write(ply)
        ax = {"lat": lat, "fwd": fwd, "up": up}[tag[:3] if tag[:2] != "up" else "up"]
        j = m["heads"][b]; off = j - ctr; off -= (off @ up) * up
        if ax @ off < 0: ax = -ax
        im = render(ply, j + 0.95 * ax, j, up, size=S, f=650)
        x, y = c_i * S, r_i * (S + 40); sheet.paste(im, (x, y + 40))
        d.text((x + 8, y + 6), f"{CN[n]} {tag.replace('lat','側').replace('fwd','前')}°・{lab}　突出 {int(fl.sum())}", font=F, fill=(240, 240, 240))
sheet.save(f"{OUT}/joint_fix_views.jpg", quality=88); print("ok")
