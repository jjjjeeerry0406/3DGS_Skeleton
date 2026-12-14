"""rembg person masks (u2net_human_seg) for each photo, saved at full size as PNG."""
import sys, glob, os
from PIL import Image
from rembg import new_session, remove
src, dst = sys.argv[1], sys.argv[2]
os.makedirs(dst, exist_ok=True)
sess = new_session("u2net_human_seg")
for f in sorted(glob.glob(os.path.join(src, "*.jpg")) + glob.glob(os.path.join(src, "*.png"))):
    im = Image.open(f).convert("RGB")
    small = im.reduce(4)
    m = remove(small, session=sess, only_mask=True)
    m.resize(im.size, Image.BILINEAR).save(os.path.join(dst, os.path.splitext(os.path.basename(f))[0] + ".png"))
    print(f, flush=True)
