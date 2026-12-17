"""RGBA input photos for MatSpray (MASK=bgcolor reads the alpha channel), person only.

alpha = 255 inside the silhouette core of the carved person 3DGS (projected into each original, distorted
photo with the COLMAP OPENCV model), the rembg human mask in the silhouette's edge band AND in every hole
enclosed by the silhouette, 0 outside (removes bystanders / light stands, restores hem parts rembg dropped).
Holes matter: on plain cloth the carved points are sparse, so empty grid cells used to become alpha=0 squares;
MatSpray's mask-entropy loss then carved square pits into the surface (dark blotches after relighting).
Two defences: (1) each Gaussian is drawn as a disc of radius = its largest std-dev (not just its centre), so
big flat Gaussians on plain cloth cover the cells between their centres; (2) an enclosed hole is filled from
rembg, and a small compact hole (< --max_hole of the image, bbox fill > 0.5, i.e. a grid artefact) is filled
even where rembg failed; a thin real gap (arm vs body) stays transparent.

python make_rgba_input.py --photos <jpg dir> --colmap <scene>/distorted/sparse/0 --person person_colmapframe.ply
       --rembg <rembg masks dir> --out <dir> [--scale 0.5]
"""
import argparse
import os
import sys

import cv2
import numpy as np
from PIL import Image, ImageFilter
from plyfile import PlyData

sys.path.insert(0, os.path.expanduser("~/gs_all_test/FastGS"))
from scene.colmap_loader import qvec2rotmat, read_extrinsics_binary, read_intrinsics_binary  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("--photos", required=True)
p.add_argument("--colmap", required=True)
p.add_argument("--person", required=True)
p.add_argument("--rembg", required=True)
p.add_argument("--out", required=True)
p.add_argument("--scale", type=float, default=0.5)
p.add_argument("--max_hole", type=float, default=0.002, help="fill compact enclosed holes smaller than this image fraction")
p.add_argument("--matte_only", action="store_true",
               help="2026-12-17: alpha = matte (e.g. GVM) inside the dilated carved silhouette; the core is NOT forced opaque\n"
                    "(the carved 3DGS keeps some floor/background, which then became PBR floaters and edge halos)")
p.add_argument("--preview", help="optional: write a contact sheet of a few results here")
args = p.parse_args()
os.makedirs(args.out, exist_ok=True)

v = PlyData.read(args.person).elements[0].data
X = np.stack([v["x"], v["y"], v["z"]], 1).astype(np.float64)
S = np.exp(np.stack([v["scale_0"], v["scale_1"], v["scale_2"]], 1).astype(np.float64)).max(1)
S = np.minimum(S, np.percentile(S, 99))   # a few huge Gaussians must not bloat the silhouette
extr = read_extrinsics_binary(os.path.join(args.colmap, "images.bin"))
intr = read_intrinsics_binary(os.path.join(args.colmap, "cameras.bin"))
G = 8  # silhouette grid = 1/8 of the photo
DISC_ERODE = 11  # extra erosion (grid cells, odd) of the Gaussian-footprint silhouette


def fill_holes(m):
    """m with every region not connected to the image border set True."""
    ff = np.pad(m.astype(np.uint8) * 255, 1)
    cv2.floodFill(ff, None, (0, 0), 255)
    return m | (ff == 0)[1:-1, 1:-1]


def fill_small_compact_holes(m, max_area):
    holes = (fill_holes(m) & ~m).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(holes)
    out = m.copy()
    for i in range(1, n):
        x, y, w, h, a = st[i]
        if a < max_area and a > 0.5 * w * h:
            out |= lab == i
    return out


previews = []
for e in sorted(extr.values(), key=lambda e: (int(__import__("re").match(r"\d+", e.name).group()), e.name)):
    c = intr[e.camera_id]
    assert c.model == "OPENCV", c.model
    fx, fy, cx, cy, k1, k2, p1, p2 = c.params
    pc = X @ qvec2rotmat(e.qvec).T + e.tvec
    front = pc[:, 2] > 0
    pc, sc = pc[front], S[front]
    x, y = pc[:, 0] / pc[:, 2], pc[:, 1] / pc[:, 2]
    r2 = x * x + y * y
    rad = 1 + k1 * r2 + k2 * r2 * r2
    xd = x * rad + 2 * p1 * x * y + p2 * (r2 + 2 * x * x)
    yd = y * rad + p1 * (r2 + 2 * y * y) + 2 * p2 * x * y
    u, w = (fx * xd + cx) / G, (fy * yd + cy) / G
    gw, gh = c.width // G, c.height // G
    ok = (u >= 0) & (w >= 0) & (u < gw) & (w < gh)
    grid = np.zeros((gh, gw), np.uint8)
    grid[w[ok].astype(int), u[ok].astype(int)] = 255
    discs = grid.copy()
    fp = sc * fx / pc[:, 2] / G                       # footprint radius in grid cells
    for uu, ww, rr in zip(u[ok], w[ok], fp[ok]):
        if rr >= 1:
            cv2.circle(discs, (int(uu), int(ww)), int(rr), 255, -1)
    sil = Image.fromarray(grid).filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MinFilter(9))  # closing
    W, H = round(c.width * args.scale), round(c.height * args.scale)
    core = np.asarray(sil.filter(ImageFilter.MinFilter(5)).resize((W, H), Image.BILINEAR)) > 127
    # discs bulge past the real outline, so they are eroded further and only fill the inside of the core
    dcore = Image.fromarray(discs).filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MinFilter(9)).filter(ImageFilter.MinFilter(DISC_ERODE))
    core |= np.asarray(dcore.resize((W, H), Image.BILINEAR)) > 127
    band = np.asarray(sil.filter(ImageFilter.MaxFilter(5)).resize((W, H), Image.BILINEAR)) > 127
    stem = os.path.splitext(e.name)[0]
    rem = np.asarray(Image.open(os.path.join(args.rembg, stem + ".png")).convert("L").resize((W, H), Image.BILINEAR))
    core = fill_holes(core) & (rem > 127) | core   # enclosed holes that rembg calls person -> solid
    band = fill_holes(band)                          # any other enclosed hole -> rembg decides
    if args.matte_only:   # trust the matte; the carve only removes bystanders / far background
        reg = fill_holes(np.asarray(sil.filter(ImageFilter.MaxFilter(15)).resize((W, H), Image.BILINEAR)) > 127)
        alpha = np.where(reg, rem, 0).astype(np.uint8)
    else:
        alpha = np.where(core, 255, np.where(band, rem, 0)).astype(np.uint8)
    solid = fill_small_compact_holes(alpha > 127, args.max_hole * W * H)
    alpha[solid & (alpha <= 127)] = 255
    left = fill_holes(alpha > 127) & ~(alpha > 127)
    rgb = Image.open(os.path.join(args.photos, e.name)).convert("RGB").resize((W, H), Image.LANCZOS)
    rgba = rgb.copy()
    rgba.putalpha(Image.fromarray(alpha))
    rgba.save(os.path.join(args.out, stem + ".png"))
    if args.preview and stem in ("1", "20", "40", "55", "67", "24"):
        bg = Image.new("RGB", (W, H), (255, 0, 255))
        bg.paste(rgb, (0, 0), Image.fromarray(alpha))
        previews.append(bg.resize((W // 4, H // 4)))
    print(e.name, f"alpha {100 * (alpha > 127).mean():.1f}%  remaining holes {int(left.sum())} px", flush=True)
if args.preview and previews:
    sheet = Image.new("RGB", (sum(i.width for i in previews), previews[0].height), "white")
    x0 = 0
    for i in previews:
        sheet.paste(i, (x0, 0)); x0 += i.width
    sheet.save(args.preview)
