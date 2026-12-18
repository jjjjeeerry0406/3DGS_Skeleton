"""2026-12-17: closer renders of joint_sim.py modes (side + 3/4 front, centred on the bent knee); optional red = protruding."""
import sys, numpy as np
sys.argv = sys.argv[:1]
from joint_sim import *
from plyfile import PlyElement
F = ImageFont.truetype("/mnt/c/Windows/Fonts/msjhbd.ttc", 30)
data = {k: load(p) for k, p in SRC.items()}
MODES = (("rest", "noclamp", None, "靜止姿勢"), ("lbs", "noclamp", "lbs", "位移＋轉向（不截短）"),
         ("trans", "noclamp", "trans", "只算位移"), ("clamp", "clamp", "lbs", "位移＋轉向＋關節截短（正式版）"))
def flags(m, Xp, covp, G, segs, legb):
    I, W = m["I"], m["W"]; legw = sum(np.where(I == b, W, 0).sum(1) for b in legb)
    ev, evec = np.linalg.eigh(covp); v = evec[:, :, 2]; s = np.sqrt(np.maximum(ev[:, 2], 0))
    rad = {b: np.percentile(seg_dist(m["X"][(I[np.arange(len(I)), W.argmax(1)] == b) & (m["op"] > 0.3)], a, c), 95) for b, (a, c) in segs.items()}
    def out(P):
        best = np.full(len(P), np.inf)
        for b, (a, c) in segs.items():
            best = np.minimum(best, seg_dist(P, G[b][:3, :3] @ a + G[b][:3, 3], G[b][:3, :3] @ c + G[b][:3, 3]) - rad[b])
        return best
    o = np.maximum(out(Xp + 2 * s[:, None] * v), out(Xp - 2 * s[:, None] * v))
    return (m["op"] > 0.3) & (legw >= 0.5) & (o > 0.02)
rows = {"plain": [], "red": []}
for key, src, mode, label in MODES:
    m = data[src]; G, segs, legb = pose(m)
    if mode is None: Xp, covp = m["X"], m["cov"]; Gu = np.tile(np.eye(4), (len(G), 1, 1))
    else: Xp, covp = deform(m, G, mode); Gu = G
    ply = f"{OUT}/posed_{key}.ply"; write_posed(m, Xp, covp, ply)
    fl = flags(m, Xp, covp, Gu, segs, legb)
    w = PlyData.read(ply).elements[0].data.copy()
    w["f_dc_0"][fl] = 0.5 / 0.28209479; w["f_dc_1"][fl] = -0.5 / 0.28209479; w["f_dc_2"][fl] = -0.5 / 0.28209479
    for p in w.dtype.names:
        if p.startswith("f_rest_"): w[p][fl] = 0
    PlyData([PlyElement.describe(w, "vertex")]).write(f"{OUT}/posed_{key}_red.ply")
    ix = {n: i for i, n in enumerate(m["names"])}; H = m["heads"]
    hip = H[ix["LeftUpLeg"]]; lat = H[ix["RightUpLeg"]] - hip; lat /= np.linalg.norm(lat)
    up = H[ix["Head"]] - H[ix["Hips"]]; up /= np.linalg.norm(up)
    toe = H[ix["LeftToeBase"]] - H[ix["LeftFoot"]]; fwd = toe - (toe @ up) * up; fwd /= np.linalg.norm(fwd)
    k = G[ix["LeftLeg"]]; knee = k[:3, :3] @ H[ix["LeftLeg"]] + k[:3, 3]
    c = (knee * 2 + hip) / 3
    for kind, path in (("plain", ply), ("red", f"{OUT}/posed_{key}_red.ply")):
        side = render(path, c - 1.15 * lat, c, up, size=800, f=1400)
        q = (-lat + fwd) / np.linalg.norm(-lat + fwd)
        front = render(path, c + 1.15 * q, c, up, size=800, f=1400)
        rows[kind].append((label + (f"　突出 {int(fl.sum())} 顆" if kind == "red" else ""), side, front))
for kind, rs in rows.items():
    S = Image.new("RGB", (800 * len(rs), 1600 + 60), (30, 30, 34)); d = ImageDraw.Draw(S)
    for i, (lab, a, b) in enumerate(rs):
        S.paste(a, (i * 800, 60)); S.paste(b, (i * 800, 860)); d.text((i * 800 + 12, 12), lab, font=F, fill=(240, 240, 240))
    S.save(f"{OUT}/joint_views_{kind}.jpg", quality=90)
print("done", {k: [r[0] for r in v] for k, v in rows.items()}["red"])
