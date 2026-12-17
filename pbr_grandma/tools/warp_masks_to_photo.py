"""Warp masks made on COLMAP-undistorted images (PINHOLE, sparse/0) back to the original distorted photos
(OPENCV camera of distorted/sparse/<n>), so they can feed make_rgba_input.py --rembg.  2026-12-17 (child GVM masks).
Usage: warp_masks_to_photo.py --dist <distorted/sparse/n> --undist <sparse/0> --masks <undist mask dir> --out <dir>"""
import argparse, os, sys
import cv2, numpy as np
sys.path.insert(0, os.path.expanduser("~/gs_all_test/FastGS"))
from scene.colmap_loader import read_extrinsics_binary, read_intrinsics_binary

p = argparse.ArgumentParser()
for a in ("--dist", "--undist", "--masks", "--out"): p.add_argument(a, required=True)
a = p.parse_args(); os.makedirs(a.out, exist_ok=True)
ed, cd = read_extrinsics_binary(f"{a.dist}/images.bin"), read_intrinsics_binary(f"{a.dist}/cameras.bin")
eu, cu = read_extrinsics_binary(f"{a.undist}/images.bin"), read_intrinsics_binary(f"{a.undist}/cameras.bin")
und = {im.name: im for im in eu.values()}
n = 0
for im in ed.values():
    stem = os.path.splitext(im.name)[0]
    mp = os.path.join(a.masks, stem + ".png")
    if im.name not in und or not os.path.exists(mp): print("skip", im.name); continue
    c = cd[im.camera_id]; assert c.model == "OPENCV", c.model
    fx, fy, cx, cy, k1, k2, p1, p2 = c.params
    Kd = np.array([[fx, 0, cx], [0, fy, cy], [0, 0, 1]]); D = np.array([k1, k2, p1, p2])
    u = cu[und[im.name].camera_id]; ufx, ufy, ucx, ucy = u.params if len(u.params) == 4 else (u.params[0], u.params[0], u.params[1], u.params[2])
    W, H = c.width, c.height
    xs, ys = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
    pts = np.stack([xs.ravel(), ys.ravel()], 1)[:, None, :]
    nrm = cv2.undistortPoints(pts, Kd, D).reshape(H, W, 2)
    mapx = (nrm[..., 0] * ufx + ucx).astype(np.float32); mapy = (nrm[..., 1] * ufy + ucy).astype(np.float32)
    m = cv2.imread(mp, cv2.IMREAD_GRAYSCALE)
    assert m.shape == (u.height, u.width), (m.shape, u.height, u.width)
    w = cv2.remap(m, mapx, mapy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    cv2.imwrite(os.path.join(a.out, stem + ".png"), w); n += 1
print("warped", n)
