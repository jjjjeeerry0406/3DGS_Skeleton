"""Render a (PBR-SH) 3DGS PLY at MatSpray's own training cameras and measure quality + blur (2026-12-17).
GT = RGBA training image composited on black; render on black.
  psnr_full / psnr_person (alpha>0.5)  -- per view, then mean
  sharp_person / sharp_head = Laplacian energy (render) / Laplacian energy (GT) inside person / head mask
      (head = top 13% of the person's mask height); 1.0 = as sharp as the photo, <1 = blurrier
Usage (fastgs env): pbr_render_eval.py --ply X.ply --base ~/MatSpray/data/<name>/base --out <prefix> [--downscale 2]"""
import argparse, json, math, os, re, sys
from types import SimpleNamespace
import numpy as np, torch, torch.nn.functional as Fn
from PIL import Image
sys.path.insert(0, os.path.expanduser("~/gs_all_test/FastGS"))
from gaussian_renderer import render_fastgs
from scene.cameras import MiniCam
from scene.colmap_loader import qvec2rotmat, read_extrinsics_binary, read_intrinsics_binary
from scene.gaussian_model import GaussianModel
from utils.graphics_utils import focal2fov, getProjectionMatrix, getWorld2View2
from plyfile import PlyData
p = argparse.ArgumentParser()
p.add_argument("--ply", required=True); p.add_argument("--base", required=True); p.add_argument("--out", required=True)
p.add_argument("--downscale", type=int, default=2); p.add_argument("--save", nargs="*", default=[])
a = p.parse_args()
nrest = sum(q.name.startswith("f_rest_") for q in PlyData.read(a.ply).elements[0].properties)
g = GaussianModel(int(round(math.sqrt(nrest / 3 + 1))) - 1); g.load_ply(a.ply); g.active_sh_degree = g.max_sh_degree
pipe = SimpleNamespace(convert_SHs_python=False, compute_cov3D_python=False, debug=False, antialiasing=False, separate_sh=True)
L = torch.tensor([[0, 1, 0], [1, -4, 1], [0, 1, 0]], dtype=torch.float32, device="cuda").view(1, 1, 3, 3)
lap = lambda x: Fn.conv2d(x.mean(0, keepdim=True)[None], L, padding=1)[0, 0] ** 2
ex = read_extrinsics_binary(f"{a.base}/sparse/0/images.bin"); cams = read_intrinsics_binary(f"{a.base}/sparse/0/cameras.bin")
rows = []
with torch.no_grad():
    for e in sorted(ex.values(), key=lambda e: int(re.match(r"\d+", e.name).group())):
        c = cams[e.camera_id]; s = a.downscale; w, h = c.width // s, c.height // s
        fx, fy = c.params[0] / s, c.params[1] / s
        fovx, fovy = focal2fov(fx, w), focal2fov(fy, h)
        wv = torch.tensor(getWorld2View2(qvec2rotmat(e.qvec).T, e.tvec)).transpose(0, 1).cuda()
        pr = getProjectionMatrix(znear=0.01, zfar=100, fovX=fovx, fovY=fovy).transpose(0, 1).cuda()
        cam = MiniCam(w, h, fovy, fovx, 0.01, 100, wv, wv.unsqueeze(0).bmm(pr.unsqueeze(0)).squeeze(0))
        r = render_fastgs(cam, g, pipe, torch.zeros(3, device="cuda"), 0.7)["render"].clamp(0, 1)
        im = np.asarray(Image.open(f"{a.base}/images/{os.path.splitext(e.name)[0]}.png").convert("RGBA").resize((w, h), Image.BICUBIC)).astype(np.float32) / 255
        al = torch.from_numpy(im[..., 3]).cuda(); gt = torch.from_numpy(im[..., :3]).permute(2, 0, 1).cuda() * al
        m = al > 0.5
        if m.sum() < 100: continue
        ys = torch.nonzero(m)[:, 0]; y0, y1 = ys.min().item(), ys.max().item()
        head = m.clone(); head[int(y0 + 0.13 * (y1 - y0)):] = False
        mse = ((r - gt) ** 2).mean().item(); msep = ((r - gt) ** 2)[:, m].mean().item()
        lr, lg = lap(r), lap(gt)
        rows.append({"view": e.name, "psnr_full": -10 * math.log10(mse), "psnr_person": -10 * math.log10(msep),
                     "sharp_person": (lr[m].mean() / lg[m].mean()).item(), "sharp_head": (lr[head].mean() / lg[head].mean()).item()})
        if os.path.splitext(e.name)[0] in a.save:
            Image.fromarray((torch.cat([gt, r], 2).permute(1, 2, 0).cpu().numpy() * 255).astype(np.uint8)).save(f"{a.out}_{os.path.splitext(e.name)[0]}.jpg", quality=90)
k = ["psnr_full", "psnr_person", "sharp_person", "sharp_head"]
S = {x: round(float(np.mean([r[x] for r in rows])), 3) for x in k}; S["views"] = len(rows); S["gaussians"] = int(g.get_xyz.shape[0])
json.dump({"summary": S, "views": rows}, open(a.out + "_eval.json", "w"), indent=1); print(json.dumps(S))
