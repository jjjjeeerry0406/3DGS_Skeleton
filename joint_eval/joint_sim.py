"""2026-12-17 evaluate splat deformation modes at a bent joint (ashin SH, left leg: thigh 100 deg up, knee 110 deg).
modes: lbs     = position + orientation follow the blended bone transform (plugin, no joint clamp)
       trans   = position follows, covariance unchanged ("translation only")
       rigid   = whole splat follows its dominant bone only
       clamp   = lbs on the joint-clamped export (current production)
metric: splats (opacity>0.3, >=50% on left-leg bones) whose 2-sigma long-axis end sticks out of the posed leg capsule
        by > 2 cm (capsule radius per bone = 95th pct of rest centre distance); same metric in rest pose = control.
renders a side view of the leg per mode."""
import math, os, struct, sys
from types import SimpleNamespace
import numpy as np, torch
from plyfile import PlyData
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, os.path.expanduser("~/gs_all_test/FastGS"))
from gaussian_renderer import render_fastgs
from scene.cameras import MiniCam
from scene.gaussian_model import GaussianModel
from utils.graphics_utils import focal2fov, getProjectionMatrix, getWorld2View2
D = "/mnt/d/fbody_3dgs/mesh_compare/joint_eval"; OUT = D
SRC = {"noclamp": f"{D}/ashin_noclamp", "clamp": "/mnt/d/fbody_3dgs/results_ashin/rig_3dgs/ue_export"}
THIGH, KNEE = float(os.environ.get("THIGH", 100)), float(os.environ.get("KNEE", 110))

def read_skin(p):
    b = open(p, "rb").read(); o = 4; _, n, nb = struct.unpack_from("<iii", b, o); o += 12; names, par, heads = [], [], []
    for _ in range(nb):
        l, = struct.unpack_from("<H", b, o); o += 2; names.append(b[o:o + l].decode().split(":")[-1]); o += l
        pp, = struct.unpack_from("<i", b, o); o += 4; par.append(pp); heads.append(struct.unpack_from("<fff", b, o)); o += 12
    X = np.frombuffer(b, "<f4", n * 3, o).reshape(n, 3).astype(np.float64); o += n * 12
    I = np.frombuffer(b, "u1", n * 4, o).reshape(n, 4).astype(int); o += n * 4
    W = np.frombuffer(b, "<f4", n * 4, o).reshape(n, 4).astype(np.float64)
    return names, np.array(par), np.array(heads, np.float64), X, I, W

def q2m(q):
    q = q / np.linalg.norm(q, axis=1, keepdims=True); w, x, y, z = q.T
    return np.stack([np.stack([1-2*(y*y+z*z), 2*(x*y-w*z), 2*(x*z+w*y)], -1), np.stack([2*(x*y+w*z), 1-2*(x*x+z*z), 2*(y*z-w*x)], -1),
                     np.stack([2*(x*z-w*y), 2*(y*z+w*x), 1-2*(x*x+y*y)], -1)], 1)

def rot(axis, deg):
    a = axis / np.linalg.norm(axis); t = math.radians(deg); K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * K @ K

def load(src):
    names, par, heads_w, Xw, I, W = read_skin(f"{src}/gs_skin.bin")
    v = PlyData.read(f"{src}/gs_rest.ply").elements[0].data
    X = np.stack([v["x"], v["y"], v["z"]], 1).astype(np.float64)
    Aw = np.c_[Xw, np.ones(len(Xw))]; T = np.linalg.lstsq(Aw, X, rcond=None)[0]          # world -> ply affine
    heads = np.c_[heads_w, np.ones(len(heads_w))] @ T
    S = np.exp(np.stack([v[f"scale_{i}"] for i in range(3)], 1).astype(np.float64))
    R = q2m(np.stack([v[f"rot_{i}"] for i in range(4)], 1).astype(np.float64))
    cov = R @ (S[:, :, None] ** 2 * np.transpose(R, (0, 2, 1)))
    return dict(names=names, par=par, heads=heads, X=X, I=I, W=W, cov=cov, v=v, op=1 / (1 + np.exp(-v["opacity"].astype(np.float64))))

def pose(m):
    nm, par, H = m["names"], m["par"], m["heads"]; ix = {n: i for i, n in enumerate(nm)}
    hip, knee, ank = H[ix["LeftUpLeg"]], H[ix["LeftLeg"]], H[ix["LeftFoot"]]; toe = H[ix["LeftToeBase"]]
    lat = H[ix["RightUpLeg"]] - hip; up = H[ix["Head"]] - H[ix["Hips"]]; up /= np.linalg.norm(up)
    fwd = toe - ank; fwd -= (fwd @ up) * up; fwd /= np.linalg.norm(fwd)
    ax = np.cross(up, fwd)                                              # lateral axis, sign fixed below
    R1 = rot(ax, THIGH)
    if (R1 @ (knee - hip)) @ fwd < 0: ax = -ax; R1 = rot(ax, THIGH)
    R2 = rot(ax, -KNEE)
    def desc(b):
        out = {b}; ch = True
        while ch:
            ch = False
            for i, p in enumerate(par):
                if p in out and i not in out: out.add(i); ch = True
        return out
    G = np.tile(np.eye(4), (len(nm), 1, 1))
    Ghip = np.eye(4); Ghip[:3, :3] = R1; Ghip[:3, 3] = hip - R1 @ hip
    Gk = np.eye(4); Gk[:3, :3] = R2; Gk[:3, 3] = knee - R2 @ knee
    for b in desc(ix["LeftUpLeg"]): G[b] = Ghip
    for b in desc(ix["LeftLeg"]): G[b] = Ghip @ Gk
    segs_rest = {ix["LeftUpLeg"]: (hip, knee), ix["LeftLeg"]: (knee, ank), ix["LeftFoot"]: (ank, toe)}
    return G, segs_rest, [ix["LeftUpLeg"], ix["LeftLeg"], ix["LeftFoot"], ix["LeftToeBase"]]

def deform(m, G, mode):
    I, W, X, cov = m["I"], m["W"], m["X"], m["cov"]
    if mode == "rigid":
        dom = I[np.arange(len(I)), W.argmax(1)]; M = G[dom]
    else:
        M = np.einsum("nk,nkij->nij", W, G[I])
    Xp = np.einsum("nij,nj->ni", M[:, :3, :3], X) + M[:, :3, 3]
    if mode == "trans": covp = cov
    else: A = M[:, :3, :3]; covp = A @ cov @ np.transpose(A, (0, 2, 1))
    return Xp, covp

def seg_dist(P, a, b):
    d = b - a; t = np.clip(((P - a) @ d) / (d @ d), 0, 1); return np.linalg.norm(P - (a + t[:, None] * d), axis=1)

def protrude(m, Xp, covp, G, segs_rest, legb):
    I, W = m["I"], m["W"]; legw = sum(np.where(I == b, W, 0).sum(1) for b in legb)
    sel = (m["op"] > 0.3) & (legw >= 0.5)
    ev, evec = np.linalg.eigh(covp[sel]); v = evec[:, :, 2]; s = np.sqrt(np.maximum(ev[:, 2], 0))
    ends = [Xp[sel] + 2 * s[:, None] * v, Xp[sel] - 2 * s[:, None] * v]
    # capsule radius per segment from the REST pose centres
    rad = {}
    for b, (a, c) in segs_rest.items():
        dom = I[np.arange(len(I)), W.argmax(1)] == b
        rad[b] = np.percentile(seg_dist(m["X"][dom & (m["op"] > 0.3)], a, c), 95)
    def out_of(P):
        best = np.full(len(P), np.inf)
        for b, (a, c) in segs_rest.items():
            ap = G[b][:3, :3] @ a + G[b][:3, 3]; cp = G[b][:3, :3] @ c + G[b][:3, 3]
            best = np.minimum(best, seg_dist(P, ap, cp) - rad[b])
        # torso/other leg: anything near the hip region counts as inside
        return best
    o = np.maximum(out_of(ends[0]), out_of(ends[1]))
    return int((o > 0.02).sum()), int(sel.sum()), float(np.percentile(o, 99.5))

def m2q(m):
    n = len(m); q = np.zeros((n, 4)); t = m[:, 0, 0] + m[:, 1, 1] + m[:, 2, 2]; c0 = t > 0
    s = np.sqrt(np.maximum(t[c0] + 1, 1e-12)) * 2
    q[c0] = np.stack([0.25 * s, (m[c0, 2, 1] - m[c0, 1, 2]) / s, (m[c0, 0, 2] - m[c0, 2, 0]) / s, (m[c0, 1, 0] - m[c0, 0, 1]) / s], 1)
    for i, (a, b, c) in enumerate(((0, 1, 2), (1, 2, 0), (2, 0, 1))):
        sel = ~c0 & (np.argmax(np.stack([m[:, 0, 0], m[:, 1, 1], m[:, 2, 2]], 1), 1) == i)
        if not sel.any(): continue
        mm = m[sel]; s = np.sqrt(np.maximum(1 + mm[:, a, a] - mm[:, b, b] - mm[:, c, c], 1e-12)) * 2
        vv = np.zeros((sel.sum(), 4)); vv[:, 0] = (mm[:, c, b] - mm[:, b, c]) / s; vv[:, 1 + a] = 0.25 * s
        vv[:, 1 + b] = (mm[:, b, a] + mm[:, a, b]) / s; vv[:, 1 + c] = (mm[:, c, a] + mm[:, a, c]) / s; q[sel] = vv
    return q

def write_posed(m, Xp, covp, path):
    from plyfile import PlyElement
    ev, evec = np.linalg.eigh(covp); evec = np.where(np.linalg.det(evec)[:, None, None] < 0, evec * np.array([1, 1, -1]), evec)
    q = m2q(evec); sc = 0.5 * np.log(np.maximum(ev, 1e-14))
    w = m["v"].copy()
    for i, k in enumerate("xyz"): w[k] = Xp[:, i]
    for i in range(3): w[f"scale_{i}"] = sc[:, i]
    for i in range(4): w[f"rot_{i}"] = q[:, i]
    PlyData([PlyElement.describe(w, "vertex")]).write(path)

pipe = SimpleNamespace(convert_SHs_python=False, compute_cov3D_python=False, debug=False, antialiasing=False, separate_sh=True)
def render(path, eye, center, upv, size=700, f=1800):
    nrest = sum(q.name.startswith("f_rest_") for q in PlyData.read(path).elements[0].properties)
    g = GaussianModel(int(round(math.sqrt(nrest / 3 + 1))) - 1); g.load_ply(path); g.active_sh_degree = g.max_sh_degree
    fwd = center - eye; fwd /= np.linalg.norm(fwd); right = np.cross(fwd, upv); right /= np.linalg.norm(right); down = np.cross(fwd, right)
    R = np.stack([right, down, fwd]); t = -R @ eye
    fov = focal2fov(f, size); wv = torch.tensor(getWorld2View2(R.T, t)).transpose(0, 1).cuda()
    pr = getProjectionMatrix(znear=0.01, zfar=100, fovX=fov, fovY=fov).transpose(0, 1).cuda()
    cam = MiniCam(size, size, fov, fov, 0.01, 100, wv, wv.unsqueeze(0).bmm(pr.unsqueeze(0)).squeeze(0))
    with torch.no_grad():
        img = render_fastgs(cam, g, pipe, torch.tensor([0.12, 0.12, 0.14], device="cuda"), 0.7)["render"].clamp(0, 1)
    return Image.fromarray((img.permute(1, 2, 0).cpu().numpy() * 255).astype(np.uint8))

if __name__ == "__main__":
    F = ImageFont.truetype("/mnt/c/Windows/Fonts/msjhbd.ttc", 26)
    res, tiles = [], []
    data = {k: load(p) for k, p in SRC.items()}
    for key, src, mode, label in (("rest", "noclamp", None, "靜止姿勢（對照）"), ("lbs", "noclamp", "lbs", "目前蒙皮・不截短"),
                                  ("trans", "noclamp", "trans", "只算位移"), ("rigid", "noclamp", "rigid", "只跟一根骨頭"),
                                  ("clamp", "clamp", "lbs", "目前蒙皮＋關節截短（正式版）")):
        m = data[src]; G, segs, legb = pose(m)
        if mode is None:
            Xp, covp = m["X"], m["cov"]; Gc = np.tile(np.eye(4), (len(G), 1, 1)); n_out, n_sel, p995 = protrude(m, Xp, covp, Gc, segs, legb)
        else:
            Xp, covp = deform(m, G, mode); n_out, n_sel, p995 = protrude(m, Xp, covp, G, segs, legb)
        res.append((label, n_out, n_sel, p995)); print(f"{label}: protruding {n_out}/{n_sel}  p99.5 {p995*100:.1f} cm", flush=True)
        ply = f"{OUT}/posed_{key}.ply"; write_posed(m, Xp, covp, ply)
        ix = {n: i for i, n in enumerate(m["names"])}; H = m["heads"]
        hip = H[ix["LeftUpLeg"]]; lat = H[ix["RightUpLeg"]] - hip; lat /= np.linalg.norm(lat)
        up = H[ix["Head"]] - H[ix["Hips"]]; up /= np.linalg.norm(up)
        kp = H[ix["LeftLeg"]] if mode is None else G[ix["LeftLeg"]][:3, :3] @ H[ix["LeftLeg"]] + G[ix["LeftLeg"]][:3, 3]
        kpp = G[ix["LeftLeg"]][:3, :3] @ H[ix["LeftLeg"]] + G[ix["LeftLeg"]][:3, 3]
        center = (hip + kpp) / 2 - 0.12 * up
        tiles.append((label, render(ply, center - 1.5 * lat, center, up, f=1300), n_out, n_sel))
    W = 700; sheet = Image.new("RGB", (W * len(tiles), W + 90), (30, 30, 34)); d = ImageDraw.Draw(sheet)
    for i, (lab, im, n_out, n_sel) in enumerate(tiles):
        sheet.paste(im, (i * W, 90)); d.text((i * W + 10, 8), lab, font=F, fill=(240, 240, 240))
        d.text((i * W + 10, 46), f"突出肢體外 > 2 cm：{n_out} 顆", font=F, fill=(255, 120, 120) if n_out > res[0][1] + 20 else (120, 220, 140))
    sheet.save(f"{OUT}/joint_modes.jpg", quality=88)
    import json; json.dump([dict(label=a, protruding=b, leg_splats=c, p995_m=e) for a, b, c, e in res], open(f"{OUT}/joint_modes.json", "w"), ensure_ascii=False, indent=1)
