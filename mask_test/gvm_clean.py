"""2026-12-17: GVM alpha (>0.5) keeping only components that touch the largest rembg (u2net_human_seg) component -> drops other people."""
import sys, os, numpy as np
from PIL import Image
from scipy import ndimage
d, g, out = sys.argv[1:4]; os.makedirs(out, exist_ok=True)
for f in sorted(os.listdir(g)):
    b = np.asarray(Image.open(f"{d}/{f}").convert("L")) > 127
    m = np.asarray(Image.open(f"{g}/{f}").convert("L")) > 127
    lb, n = ndimage.label(b); core = lb == (1 + np.argmax(ndimage.sum(b, lb, range(1, n + 1))))
    lm, _ = ndimage.label(m); keep = np.unique(lm[core & m]); keep = keep[keep > 0]
    r = np.isin(lm, keep)
    Image.fromarray((r * 255).astype(np.uint8)).save(f"{out}/{f}"); print(f, "gvm %.1f%% kept %.1f%%" % (100 * m.mean(), 100 * r.mean()))
