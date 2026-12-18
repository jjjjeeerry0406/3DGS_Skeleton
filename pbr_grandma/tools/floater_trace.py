"""2026-12-18: trace where the PBR floaters come from, stage by stage (feng, 2026-12-16 run).
Stages: COLMAP points MatSpray starts from (output/<n>/3dgs/input.ply) -> MatSpray 3DGS geometry (iteration_70000)
-> final PBR ply.  Reference person = GVM matte (photo space) warped into MatSpray's undistorted training views.
Views whose warped GVM matte overlaps the training alpha with IoU < 0.85 are skipped (misaligned).
A point is a floater if its centre lands outside the GVM matte (dilated 6 px at 1/2 res) in >= 2 views.
For each floater: in how many of those 'outside' views did the TRAINING alpha say opaque (alpha > 127 while GVM = 0)?
 -> 'taught by bad alpha'.  Also where it sits: floor (lowest 4% of the person height along the camera-up axis, ~7 cm)
or beside the body.  Usage: floater_trace.py <name> <final pbr ply> <gvm photo dir> <out json>"""
import json, os, sys
import cv2, numpy as np, torch
from plyfile import PlyData
import importlib.util as _iu
_sp = _iu.spec_from_file_location("colmap_loader", os.path.expanduser("~/gs_all_test/FastGS/scene/colmap_loader.py"))
_cl = _iu.module_from_spec(_sp); _sp.loader.exec_module(_cl)
NAME, FINAL, GVM, OUT = sys.argv[1:5]
B = os.path.expanduser(f"~/MatSpray/data/{NAME}/base"); O = os.path.expanduser(f"~/MatSpray/output/{NAME}/3dgs")
eu, cu = _cl.read_extrinsics_binary(f"{B}/sparse/0/images.bin"), _cl.read_intrinsics_binary(f"{B}/sparse/0/cameras.bin")
ed, cd = _cl.read_extrinsics_binary(f"{B}/distorted/sparse/0/images.bin"), _cl.read_intrinsics_binary(f"{B}/distorted/sparse/0/cameras.bin")
dist = {im.name: im for im in ed.values()}
views = []; bad_px = []; skipped = []
for im in eu.values():
    stem = os.path.splitext(im.name)[0]; c = cu[im.camera_id]; fx, fy, cx, cy = c.params[:4]
    al = cv2.imread(f"{B}/images/{stem}.png", cv2.IMREAD_UNCHANGED)[..., 3]; H, W = al.shape
    g = cv2.imread(f"{GVM}/{stem}.png", cv2.IMREAD_GRAYSCALE)
    dc = cd[dist[im.name].camera_id]
    if dc.model == "OPENCV": dfx, dfy, dcx, dcy, k1, k2, p1, p2 = dc.params
    elif dc.model == "SIMPLE_RADIAL": (dfx, dcx, dcy, k1), dfy, k2, p1, p2 = dc.params, dc.params[0], 0, 0, 0
    else: raise SystemExit(dc.model)
    xs, ys = np.meshgrid(np.arange(W, dtype=np.float64), np.arange(H, dtype=np.float64))
    rays = np.stack([(xs - cx) / fx, (ys - cy) / fy, np.ones_like(xs)], -1).reshape(-1, 1, 3)
    pd, _ = cv2.projectPoints(rays, np.zeros(3), np.zeros(3), np.array([[dfx, 0, dcx], [0, dfy, dcy], [0, 0, 1]]), np.array([k1, k2, p1, p2]))
    sx, sy = g.shape[1] / dc.width, g.shape[0] / dc.height
    mp = pd.reshape(H, W, 2).astype(np.float32); mp[..., 0] *= sx; mp[..., 1] *= sy
    gv = cv2.remap(g, mp[..., 0], mp[..., 1], cv2.INTER_LINEAR, borderValue=0) > 127
    gd = cv2.dilate(gv.astype(np.uint8), np.ones((13, 13), np.uint8)) > 0
    bad = (al > 127) & ~gv
    iou = float((gv & (al > 127)).sum()) / max(1, (gv | (al > 127)).sum())
    if iou < 0.85: skipped.append((stem, round(iou, 3))); continue      # GVM matte not aligned with this view (e.g. 46, 71)
    bad_px.append(float(bad.sum()) / max(1, (al > 127).sum()))
    views.append(dict(R=torch.tensor(_cl.qvec2rotmat(im.qvec)), t=torch.tensor(im.tvec), K=(fx, fy, cx, cy),
                      gd=torch.tensor(gd), bad=torch.tensor(bad), up=-_cl.qvec2rotmat(im.qvec)[1]))
print(f"skipped {len(skipped)} misaligned views {skipped}"); print(f"{len(views)} views; training-alpha pixels outside GVM: mean {np.mean(bad_px)*100:.1f}% (max {np.max(bad_px)*100:.1f}%)", flush=True)
UP = np.mean([v["up"] for v in views], 0); UP /= np.linalg.norm(UP)


def load(path):
    v = PlyData.read(path).elements[0].data; X = np.stack([v["x"], v["y"], v["z"]], 1).astype(np.float64)
    op = 1 / (1 + np.exp(-v["opacity"].astype(np.float64))) if "opacity" in v.dtype.names else np.ones(len(X))
    return X, op


def trace(X):
    Xt = torch.tensor(X); n = len(X); out = torch.zeros(n, dtype=torch.int32); badc = torch.zeros(n, dtype=torch.int32)
    for v in views:
        P = Xt @ v["R"].T + v["t"]; z = P[:, 2]; fx, fy, cx, cy = v["K"]
        u = (P[:, 0] / z * fx + cx).round().long(); w = (P[:, 1] / z * fy + cy).round().long()
        H, W = v["gd"].shape; ok = (z > 0) & (u >= 0) & (w >= 0) & (u < W) & (w < H)
        o = torch.zeros(n, dtype=torch.bool); b = torch.zeros(n, dtype=torch.bool)
        o[ok] = ~v["gd"][w[ok], u[ok]]; b[ok] = v["bad"][w[ok], u[ok]]
        out += o.int(); badc += (o & b).int()
    return out.numpy(), badc.numpy()


res = {"views_used": len(views), "views_skipped": skipped, "bad_alpha_px_pct_mean": round(np.mean(bad_px) * 100, 1), "bad_alpha_px_pct_max": round(np.max(bad_px) * 100, 1)}
for stage, path in (("colmap_init", f"{O}/input.ply"), ("matspray_3dgs", f"{O}/point_cloud/iteration_70000/point_cloud.ply"), ("final_pbr", FINAL)):
    X, op = load(path); out, badc = trace(X); flo = out >= 2; body = ~flo
    h = X @ UP; floor_h = np.percentile(h[body & (op > 0.3)], 0.5)
    top_h = np.percentile(h[body & (op > 0.3)], 99.5)
    floor = flo & (h < floor_h + 0.04 * (top_h - floor_h))      # lowest 4% of the person height (COLMAP units are arbitrary)
    taught = flo & (badc >= np.maximum(1, out // 2))              # at least half of its outside views had opaque training alpha
    vis = op > 0.3
    r = dict(n=int(len(X)), floaters=int(flo.sum()), floaters_pct=round(float(flo.mean()) * 100, 2),
             floaters_opaque=int((flo & vis).sum()), floor=int((floor).sum()), floor_opaque=int((floor & vis).sum()),
             taught_by_bad_alpha=int(taught.sum()), taught_pct_of_floaters=round(float(taught.sum()) / max(1, flo.sum()) * 100, 1),
             taught_opaque=int((taught & vis).sum()))
    res[stage] = r; print(stage, r, flush=True)
    np.save(OUT.replace(".json", f"_{stage}_flag.npy"), np.stack([flo, taught, floor], 1))
json.dump(res, open(OUT, "w"), indent=1)
