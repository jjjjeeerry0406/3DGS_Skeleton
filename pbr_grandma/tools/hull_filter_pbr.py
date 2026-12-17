"""Remove floaters from a MatSpray PBR PLY (2026-12-17).
A Gaussian is a floater if its centre projects OUTSIDE the person alpha (dilated by --dilate px) in >= --min_out
training views of MatSpray's own COLMAP (data/<name>/base/sparse/0 + RGBA images), or if it is not 26-connected
(voxel --vox, model units) to the main body.  Writes <out>.ply (+ <out>_flag.npy, stats json).
Usage: hull_filter_pbr.py --ply point_cloud_pbr_sh.ply --base ~/MatSpray/data/<name>/base --out <prefix>"""
import argparse, json, os, sys
import numpy as np, torch
from plyfile import PlyData, PlyElement
from PIL import Image
from scipy import ndimage
import importlib.util as _iu   # load FastGS colmap_loader alone (scene/__init__ needs CUDA extensions)
_sp = _iu.spec_from_file_location("colmap_loader", os.path.expanduser("~/gs_all_test/FastGS/scene/colmap_loader.py"))
_cl = _iu.module_from_spec(_sp); _sp.loader.exec_module(_cl)
qvec2rotmat, read_extrinsics_binary, read_intrinsics_binary = _cl.qvec2rotmat, _cl.read_extrinsics_binary, _cl.read_intrinsics_binary
p = argparse.ArgumentParser()
p.add_argument("--ply", required=True); p.add_argument("--base", required=True); p.add_argument("--out", required=True)
p.add_argument("--dilate", type=int, default=6); p.add_argument("--min_out", type=int, default=2)
p.add_argument("--vox", type=float, default=0.02); p.add_argument("--no_detach", action="store_true"); p.add_argument("--scale", type=int, default=4)
a = p.parse_args()
v = PlyData.read(a.ply).elements[0].data
X = np.stack([v["x"], v["y"], v["z"]], 1).astype(np.float64); n = len(X)
Xt = torch.tensor(X, device="cuda")
ex = read_extrinsics_binary(f"{a.base}/sparse/0/images.bin"); cams = read_intrinsics_binary(f"{a.base}/sparse/0/cameras.bin")
out = torch.zeros(n, dtype=torch.int32, device="cuda"); seen = torch.zeros(n, dtype=torch.int32, device="cuda")
d = max(1, round(a.dilate / a.scale))
for im in ex.values():
    c = cams[im.camera_id]; fx, fy, cx, cy = c.params[:4] if len(c.params) >= 4 else (c.params[0], c.params[0], c.params[1], c.params[2])
    al = np.asarray(Image.open(f"{a.base}/images/{os.path.splitext(im.name)[0]}.png"))[..., 3]
    s = a.scale; m = ndimage.maximum_filter((al > 127)[::s, ::s].astype(np.uint8), size=2 * d + 1)
    R = torch.tensor(qvec2rotmat(im.qvec), device="cuda"); t = torch.tensor(im.tvec, device="cuda")
    P = Xt @ R.T + t; z = P[:, 2]
    u = ((P[:, 0] / z * fx + cx) / s).long(); w = ((P[:, 1] / z * fy + cy) / s).long()
    ok = (z > 0) & (u >= 0) & (w >= 0) & (u < m.shape[1]) & (w < m.shape[0])
    M = torch.tensor(m, device="cuda")
    inside = torch.zeros(n, dtype=torch.bool, device="cuda"); inside[ok] = M[w[ok], u[ok]] > 0
    seen += ok.int(); out += (ok & ~inside).int()
hull = (out >= a.min_out).cpu().numpy()
op = 1 / (1 + np.exp(-v["opacity"])); keep = (op > 0.05) & ~hull
lo = X.min(0); I = np.floor((X - lo) / a.vox).astype(np.int64)
occ = np.zeros(I.max(0) + 1, bool); occ[tuple(I[keep].T)] = True
lab, nc = ndimage.label(occ, np.ones((3, 3, 3))); cnt = np.bincount(lab.ravel()); cnt[0] = 0
detached = lab[tuple(I.T)] != cnt.argmax()
flo = hull if a.no_detach else hull | detached
st = {"n": n, "views": len(ex), "hull_out": int(hull.sum()), "detached_extra": int((detached & ~hull).sum()),
      "removed": int(flo.sum()), "removed_frac": round(float(flo.mean()), 4), "removed_opacity_gt_0.3": int((flo & (op > .3)).sum())}
print(json.dumps(st))
np.save(a.out + "_flag.npy", flo); json.dump(st, open(a.out + "_stats.json", "w"), indent=1)
PlyData([PlyElement.describe(v[~flo], "vertex")]).write(a.out + ".ply")
