import csv, os
import numpy as np
from PIL import Image, ImageDraw, ImageFont
S = "/mnt/d/fbody_3dgs/data_grandma/grandma/21285/Data/jpg/"
M = os.path.expanduser("~/fbody_3dgs/gs_grandma/21285/masks/")
O = os.path.expanduser("~/fbody_3dgs/report/")
stats = {r["name"]: r for r in csv.DictReader(open(O + "image_stats.csv"))}
tilt = {r["name"]: r for r in csv.DictReader(open(O + "camera_tilt.csv"))}
# mask-based framing stats
rows = []
for name in stats:
    m = np.asarray(Image.open(M + name[:-4] + ".png").reduce(8)) > 127
    area = m.mean() * 100
    touch = [side for side, e in (("top", m[0]), ("bottom", m[-1]), ("left", m[:, 0]), ("right", m[:, -1])) if e.sum() > 3]
    rows.append(dict(name=name, person_area_pct=round(area, 1), cut_sides="/".join(touch)))
with open(O + "framing.csv", "w", newline="") as fp:
    w = csv.DictWriter(fp, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
cut = [r for r in rows if r["cut_sides"]]
print("images with person cut by frame edge:", len(cut), "/", len(rows))
print("area pct: min %.1f median %.1f max %.1f" % (min(r["person_area_pct"] for r in rows), np.median([r["person_area_pct"] for r in rows]), max(r["person_area_pct"] for r in rows)))
from collections import Counter; print(Counter(s for r in cut for s in r["cut_sides"].split("/")))

def font(sz):
    for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",):
        if os.path.exists(f): return ImageFont.truetype(f, sz)
    return ImageFont.load_default()
F = font(28)
def thumb(name, h=600, label=None, horizon=False):
    im = Image.open(S + name).convert("RGB"); im = im.resize((round(im.width * h / im.height), h))
    d = ImageDraw.Draw(im)
    if horizon:  # draw the true-vertical direction (from floor normal) through the image center
        rl = np.radians(float(tilt[name]["roll_deg"]))
        cx, cy, L = im.width / 2, im.height / 2, h * 0.45
        d.line([(cx - L * np.sin(rl), cy + L * np.cos(rl)), (cx + L * np.sin(rl), cy - L * np.cos(rl))], fill=(0, 255, 0), width=5)
        d.line([(cx, cy - L), (cx, cy + L)], fill=(255, 255, 255), width=2)
    if label:
        d.rectangle([0, 0, im.width, 40], fill=(0, 0, 0)); d.text((8, 5), label, fill="white", font=F)
    return im
def row(ims, out):
    W = sum(i.width for i in ims) + 10 * (len(ims) - 1); c = Image.new("RGB", (W, ims[0].height), "white"); x = 0
    for i in ims: c.paste(i, (x, 0)); x += i.width + 10
    c.save(O + "img/" + out, quality=90)
# 1 tilt
row([thumb(n, label=f"{n}  roll {float(tilt[n]['roll_deg']):+.0f}°", horizon=True) for n in ("24.jpg", "12.jpg", "11.jpg", "36.jpg")], "issue_tilt.jpg")
# 2 blur: center crops of person (full-res)
def crop(name, label):
    im = Image.open(S + name).convert("RGB"); m = np.asarray(Image.open(M + name[:-4] + ".png")) > 127
    ys, xs = np.nonzero(m); cy, cx = int(np.median(ys)), int(np.median(xs))
    c = im.crop((cx - 400, cy - 500, cx + 400, cy + 500)).resize((480, 600)); d = ImageDraw.Draw(c)
    d.rectangle([0, 0, 480, 40], fill=(0, 0, 0)); d.text((8, 5), label, fill="white", font=F); return c
sh = sorted(stats.values(), key=lambda r: float(r["sharpness"]))
row([crop(n, f"{n} sharp={float(stats[n]['sharpness']):.0f}") for n in ("9.jpg", "21.jpg", "11.jpg", "23.jpg")], "issue_blur.jpg")
# 3 mask failures + bystanders
def over(name, label):
    a = np.asarray(Image.open(S + name).convert("RGB").reduce(6)).astype(float)
    m = np.asarray(Image.open(M + name[:-4] + ".png").reduce(6))[..., None] / 255
    im = Image.fromarray((a * (0.25 + 0.75 * m)).astype(np.uint8)); im = im.resize((round(im.width * 600 / im.height), 600))
    d = ImageDraw.Draw(im); d.rectangle([0, 0, im.width, 40], fill=(0, 0, 0)); d.text((8, 5), label, fill="white", font=F); return im
row([over("40.jpg", "40: hem lost"), over("55.jpg", "55: hem + bystander"), over("67.jpg", "67: hem lost"), over("20.jpg", "20: 2 bystanders")], "issue_mask.jpg")
# 4 framing examples: most cut
cut_sorted = sorted(rows, key=lambda r: -r["person_area_pct"])
row([thumb(r["name"], label=f"{r['name']} cut:{r['cut_sides']}") for r in cut_sorted[:4]], "issue_framing.jpg")
row([thumb(n, label=n) for n in ("1.jpg", "20.jpg", "40.jpg", "60.jpg")], "input_examples.jpg")
