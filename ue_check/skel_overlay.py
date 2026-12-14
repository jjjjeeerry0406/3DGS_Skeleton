import os, sys, struct, numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from plyfile import PlyData
D, OUT = sys.argv[1], sys.argv[2]
B2P = np.array([[0,-1,0],[0,0,-1],[1,0,0]], float)
v = PlyData.read(D + "/gs_rest.ply")["vertex"]
P = np.stack([v["x"], v["y"], v["z"]], 1).astype(float) @ B2P          # back to Blender world
C0 = 0.28209479177387814
col = np.clip(0.5 + C0 * np.stack([v["f_dc_0"], v["f_dc_1"], v["f_dc_2"]], 1), 0, 1)
op = 1 / (1 + np.exp(-np.asarray(v["opacity"], float)))
keep = op > 0.3; P, col = P[keep], col[keep]
f = open(D + "/gs_skin.bin", "rb").read(); o = 4
ver, n, nb = struct.unpack_from("<iii", f, o); o += 12
names, par, heads = [], [], []
for _ in range(nb):
    L, = struct.unpack_from("<H", f, o); o += 2
    names.append(f[o:o + L].decode()); o += L
    p, = struct.unpack_from("<i", f, o); o += 4
    h = struct.unpack_from("<fff", f, o); o += 12
    par.append(p); heads.append(h)
H = np.array(heads)
short = [nm.split(":")[-1].replace("mixamorig", "") for nm in names]
# views: (title, right axis, depth axis)  -- Blender: Z up; character front faces -Y
views = [("正面 Front", np.array([1, 0, 0]), np.array([0, 1, 0])),
         ("左側 Left", np.array([0, -1, 0]), np.array([1, 0, 0])),
         ("背面 Back", np.array([-1, 0, 0]), np.array([0, -1, 0])),
         ("右側 Right", np.array([0, 1, 0]), np.array([-1, 0, 0]))]
from matplotlib import font_manager
for fp in ["/home/jerrysun900406/.local/share/fonts/msjh.ttc"]:
    font_manager.fontManager.addfont(fp)
plt.rcParams["font.sans-serif"] = ["Microsoft JhengHei", "DejaVu Sans"]
# MIA-predicted joints (captured pose, normalized space) -> Blender world via normed.ply -> gs_rest fit
MJ = None
if len(sys.argv) > 3 and sys.argv[3].endswith(".glb"):
    # MIA joints.glb: its point cloud and joint spheres share one space -> fit that space to the splats
    import json
    b = open(sys.argv[3], "rb").read(); jl = struct.unpack_from("<I", b, 12)[0]
    J = json.loads(b[20:20 + jl]); off0 = 20 + jl + 8
    N, mj, mnames = None, [], []
    for node in J["nodes"]:
        if "mesh" not in node:
            continue
        a = J["accessors"][J["meshes"][node["mesh"]]["primitives"][0]["attributes"]["POSITION"]]
        nm = node.get("name", "")
        if nm == "mesh":
            bv = J["bufferViews"][a["bufferView"]]
            N = np.frombuffer(b, np.float32, a["count"] * 3, off0 + bv.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, 3).astype(float)
        elif ":" in nm or nm.startswith("mixamo"):
            mnames.append(nm); mj.append((np.array(a["min"]) + np.array(a["max"])) / 2)
    Pall = np.stack([v["x"], v["y"], v["z"]], 1).astype(float) @ B2P
    X = np.hstack([N, np.ones((len(N), 1))]); Am, *_ = np.linalg.lstsq(X, Pall, rcond=None)
    print("joints.glb points->world fit max err", np.abs(X @ Am - Pall).max())
    MJ = {nm: np.append(p, 1) @ Am for nm, p in zip(mnames, mj)}
    dev = {nm: np.linalg.norm(MJ[nm] - H[i]) for i, nm in enumerate(names) if nm in MJ}
    for nm, d in sorted(dev.items(), key=lambda kv: -kv[1]):
        print(f"  {nm:28s} {d*100:6.1f} cm")
elif len(sys.argv) > 4:
    nv = PlyData.read(sys.argv[3])["vertex"]
    N = np.stack([nv["x"], nv["y"], nv["z"]], 1).astype(float)
    Pall = np.stack([v["x"], v["y"], v["z"]], 1).astype(float) @ B2P
    X = np.hstack([N, np.ones((len(N), 1))]); Am, *_ = np.linalg.lstsq(X, Pall, rcond=None)
    print("normed->world fit max err", np.abs(X @ Am - Pall).max())
    mj = np.load(sys.argv[4]); mnames = open(sys.argv[5]).read().split("\n")
    MJ = {nm: np.append(p, 1) @ Am for nm, p in zip(mnames, mj)}
    dev = {nm: np.linalg.norm(MJ[nm] - H[i]) for i, nm in enumerate(names) if nm in MJ}
    for nm, d in sorted(dev.items(), key=lambda kv: -kv[1]):
        print(f"  {nm:28s} {d*100:6.1f} cm")

fig, axs = plt.subplots(1, 4, figsize=(24, 10), facecolor="white")
z = np.array([0, 0, 1])
for ax, (title, r, d) in zip(axs, views):
    x, y, dep = P @ r, P @ z, P @ d
    order = np.argsort(-dep)            # far first
    ax.scatter(x[order], y[order], c=col[order], s=1.2, alpha=0.35, linewidths=0)
    hx, hy = H @ r, H @ z
    for j, p in enumerate(par):
        if p >= 0:
            ax.plot([hx[p], hx[j]], [hy[p], hy[j]], "-", color="#d62728", lw=2.2, zorder=5)
    ax.scatter(hx, hy, s=40, c="#ffdd00", edgecolors="black", linewidths=0.8, zorder=6)
    if MJ is not None:
        mk = [MJ[nm] for nm in names if nm in MJ]
        mk = np.array(mk)
        ax.scatter(mk @ r, mk @ z, s=60, facecolors="none", edgecolors="#1f77b4", linewidths=1.6, zorder=7)
    if title.startswith("正面"):
        for j, s in enumerate(short):
            ax.annotate(s, (hx[j], hy[j]), xytext=(4, 2), textcoords="offset points", fontsize=7, color="#1f3b99", zorder=7)
    ax.set_title(title, fontsize=16); ax.set_aspect("equal"); ax.axis("off")
fig.suptitle(os.environ.get("OV_TITLE", "21314") + " 3DGS（建模姿勢）+ 骨架檔骨架：紅線＝骨頭、黃點＝骨架檔關節、藍圈＝MIA 預測關節", fontsize=18)
plt.tight_layout(); plt.savefig(OUT, dpi=110); print("saved", OUT, "splats", len(P), "bones", nb)
