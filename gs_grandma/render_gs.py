"""Render 3DGS .ply with the FastGS rasterizer (for the report).

train-view mode : --scene <colmap undistorted dir> --names 1.jpg 20.jpg ... -> GT | render pairs + PSNR over all views
orbit mode      : --orbit --az 0 90 180 270 -> white-background turntable views of a Y-up model
"""
import argparse
import math
import os
import sys
from types import SimpleNamespace

import numpy as np
import torch
from PIL import Image

sys.path.insert(0, os.path.expanduser("~/gs_all_test/FastGS"))
from gaussian_renderer import render_fastgs  # noqa: E402
from scene.cameras import MiniCam  # noqa: E402
from scene.colmap_loader import qvec2rotmat, read_extrinsics_binary, read_intrinsics_binary  # noqa: E402
from scene.gaussian_model import GaussianModel  # noqa: E402
from utils.graphics_utils import focal2fov, getProjectionMatrix, getWorld2View2  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("--ply", required=True)
p.add_argument("--out", required=True, help="output prefix")
p.add_argument("--scene")
p.add_argument("--names", nargs="*", default=[])
p.add_argument("--downscale", type=int, default=4)
p.add_argument("--orbit", action="store_true")
p.add_argument("--az", type=float, nargs="*", default=[0, 90, 180, 270])
p.add_argument("--elev", type=float, default=10)
p.add_argument("--size", type=int, default=900)
p.add_argument("--psnr", action="store_true")
p.add_argument("--masks", help="person masks (<stem>.png) of the undistorted images -> also PSNR inside the mask")
args = p.parse_args()

pipe = SimpleNamespace(convert_SHs_python=False, compute_cov3D_python=False, debug=False, antialiasing=False,
                       separate_sh=True)
from plyfile import PlyData  # noqa: E402

_n_rest = sum(pr.name.startswith("f_rest_") for pr in PlyData.read(args.ply).elements[0].properties)
g = GaussianModel(int(round(math.sqrt(_n_rest / 3 + 1))) - 1)
g.load_ply(args.ply)
g.active_sh_degree = g.max_sh_degree


def make_cam(R_w2c, t, fx, fy, w, h, znear=0.01, zfar=100):
    fovx, fovy = focal2fov(fx, w), focal2fov(fy, h)
    wv = torch.tensor(getWorld2View2(R_w2c.T, t)).transpose(0, 1).cuda()
    proj = getProjectionMatrix(znear=znear, zfar=zfar, fovX=fovx, fovY=fovy).transpose(0, 1).cuda()
    return MiniCam(w, h, fovy, fovx, znear, zfar, wv, wv.unsqueeze(0).bmm(proj.unsqueeze(0)).squeeze(0))


@torch.no_grad()
def draw(cam, bg):
    img = render_fastgs(cam, g, pipe, torch.tensor(bg, dtype=torch.float32, device="cuda"), 0.7)["render"]
    return img.clamp(0, 1)


def to_pil(t):
    return Image.fromarray((t.permute(1, 2, 0).cpu().numpy() * 255).astype(np.uint8))


if args.scene:
    extr = read_extrinsics_binary(os.path.join(args.scene, "sparse/0/images.bin"))
    intr = read_intrinsics_binary(os.path.join(args.scene, "sparse/0/cameras.bin"))
    psnrs, psnr_person = {}, {}
    for e in sorted(extr.values(), key=lambda e: (int(__import__("re").match(r"\d+", e.name).group()), e.name)):
        if not args.psnr and e.name not in args.names:
            continue
        c = intr[e.camera_id]
        s = args.downscale
        w, h = c.width // s, c.height // s
        cam = make_cam(qvec2rotmat(e.qvec), e.tvec, c.params[0] / s, c.params[1] / s, w, h)
        r = draw(cam, [0, 0, 0])
        gt = Image.open(os.path.join(args.scene, "images", e.name)).convert("RGB").resize((w, h), Image.BICUBIC)
        gtt = torch.from_numpy(np.asarray(gt)).permute(2, 0, 1).float().cuda() / 255
        mse = ((r - gtt) ** 2).mean().item()
        psnrs[e.name] = -10 * math.log10(mse)
        if args.masks:
            m = Image.open(os.path.join(args.masks, os.path.splitext(e.name)[0] + ".png")).convert("L").resize((w, h))
            mt = torch.from_numpy(np.asarray(m) > 127).cuda()
            if mt.any():
                mse_p = ((r - gtt) ** 2)[:, mt].mean().item()
                psnr_person[e.name] = -10 * math.log10(mse_p)
        if e.name in args.names:
            pair = Image.new("RGB", (2 * w + 8, h), "white")
            pair.paste(gt, (0, 0))
            pair.paste(to_pil(r), (w + 8, 0))
            pair.save(f"{args.out}_{e.name[:-4]}.jpg", quality=90)
    if args.psnr:
        v = np.array(list(psnrs.values()))
        with open(f"{args.out}_psnr.csv", "w") as fp:
            fp.write("name,psnr,psnr_person\n" + "".join(
                f"{k},{x:.2f},{psnr_person[k]:.2f}\n" if k in psnr_person else f"{k},{x:.2f},\n" for k, x in psnrs.items()))
        print(f"PSNR (training views, downscale {args.downscale}): mean {v.mean():.2f} min {v.min():.2f} max {v.max():.2f}")
        if psnr_person:
            vp = np.array(list(psnr_person.values()))
            print(f"PSNR person region: mean {vp.mean():.2f} min {vp.min():.2f} max {vp.max():.2f}")
        worst = sorted(psnrs.items(), key=lambda kv: kv[1])[:5]
        print("worst:", [(k, round(x, 2)) for k, x in worst])

if args.orbit:
    xyz = g.get_xyz.detach().cpu().numpy()
    lo, hi = np.percentile(xyz, 0.5, 0), np.percentile(xyz, 99.5, 0)
    center = (lo + hi) / 2
    H = max(hi[1] - lo[1], np.linalg.norm((hi - lo)[[0, 2]]))
    f = args.size * 2.5
    dist = f * H * 1.12 / args.size
    for az in args.az:
        a, el = math.radians(az), math.radians(args.elev)
        eye = center + dist * np.array([math.sin(a) * math.cos(el), math.sin(el), math.cos(a) * math.cos(el)])
        fwd = center - eye; fwd /= np.linalg.norm(fwd)
        right = np.cross(fwd, [0, 1.0, 0]); right /= np.linalg.norm(right)
        down = np.cross(fwd, right)
        R = np.stack([right, down, fwd])  # rows = camera axes in world (x right, y down, z fwd)
        cam = make_cam(R, -R @ eye, f, f, args.size, args.size)
        to_pil(draw(cam, [1, 1, 1])).save(f"{args.out}_az{int(az):03d}.png")
    print("orbit done; height", H)
