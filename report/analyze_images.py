"""Per-photo quality stats for the 3DGS report -> CSV.
EXIF time/exposure/ISO, sharpness (variance of Laplacian on 1/4-res gray), brightness,
clipped highlights, mean RGB (color cast), and dominant line tilt (Hough on vertical edges)."""
import csv, glob, os, sys
import numpy as np
from PIL import Image, ExifTags
import cv2

src, out = sys.argv[1], sys.argv[2]
rows = []
for f in sorted(glob.glob(os.path.join(src, "*.jpg")), key=lambda p: int(os.path.basename(p)[:-4])):
    im = Image.open(f)
    e = im.getexif(); ex = e.get_ifd(0x8769)
    d = {ExifTags.TAGS.get(k, k): v for k, v in list(e.items()) + list(ex.items())}
    a = np.asarray(im.convert("RGB").reduce(4)).astype(np.float32)
    g = cv2.cvtColor(a.astype(np.uint8), cv2.COLOR_RGB2GRAY)
    sharp = cv2.Laplacian(g, cv2.CV_64F).var()
    # tilt: median deviation from vertical of long near-vertical line segments (light stands, walls)
    edges = cv2.Canny(g, 60, 160)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 360, 80, minLineLength=g.shape[0] // 6, maxLineGap=8)
    tilts = []
    if lines is not None:
        for x1, y1, x2, y2 in np.asarray(lines).reshape(-1, 4):
            ang = np.degrees(np.arctan2(x2 - x1, y2 - y1))
            ang = (ang + 90) % 180 - 90
            if abs(ang) < 25:
                tilts.append(ang)
    rows.append(dict(
        name=os.path.basename(f), time=d.get("DateTimeOriginal") or d.get("DateTime"),
        exposure_s=float(d.get("ExposureTime") or 0), iso=d.get("ISOSpeedRatings"),
        sharpness=round(sharp, 1), brightness=round(float(g.mean()), 1),
        clipped_pct=round(float((a.max(-1) >= 250).mean() * 100), 2),
        r=round(float(a[..., 0].mean()), 1), g=round(float(a[..., 1].mean()), 1), b=round(float(a[..., 2].mean()), 1),
        tilt_deg=round(float(np.median(tilts)), 2) if tilts else "", n_lines=len(tilts),
    ))
    print(rows[-1], flush=True)
with open(out, "w", newline="") as fp:
    w = csv.DictWriter(fp, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
