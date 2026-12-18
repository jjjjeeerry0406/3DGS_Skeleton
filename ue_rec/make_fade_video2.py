"""2026-12-17: 3-column fade video: before (no fade) / v1 (fade all 4 cm, first test: outer-thigh holes, dots under the arm)
/ v2 (limb-clean weights + foreign-only 2.5 cm + hard cut). Cropped to the two performers; 0.5x speed."""
import glob, json, os, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont
S = "/mnt/d/fbody_3dgs/ue_rm_test/work/fade_video2"; FR = S + "/frames"; OUT = S + "/compose"
FF = "/home/jerrysun900406/miniconda3/envs/lyra2/bin/ffmpeg"; os.makedirs(OUT, exist_ok=True)
rec = json.load(open(S + "/rec.json")); an = rec["anims"]["sh"]
NAMES = {"kick": "踢腿", "arm_gesture": "手臂動作", "MM_Jump": "跳躍"}; bounds = []; t = 0
for name, n in an: bounds.append((t, t + n, next(v for k, v in NAMES.items() if name.startswith(k)))); t += n
anim = lambda k: next(l for a, b, l in bounds if a <= k < b)
F = ImageFont.truetype("/mnt/c/Windows/Fonts/msjhbd.ttc", 26); FS = ImageFont.truetype("/mnt/c/Windows/Fonts/msjh.ttc", 22)
TAGS = (("before", "修正前（正式版：關節截短）", (255, 255, 255)), ("v1", "第一版淡化（全部骨頭 4 cm 漸變）", (255, 170, 120)),
        ("v2", "第二版（清手腳權重＋只淡化外來部位＋硬切）", (255, 220, 120)))
ks = sorted(int(os.path.basename(p)[-8:-4]) for p in glob.glob(FR + "/before_f*.png"))
ks = [k for k in ks if all(os.path.exists(f"{FR}/{t}_f{k:04d}.png") for t, _, _ in TAGS)]
CROP = (380, 150, 1020, 510); W, H = 640, 360
def frame(k):
    im = Image.new("RGB", (1920, 88 + H + 40), (0, 0, 0)); d = ImageDraw.Draw(im)
    for i, (t, lab, col) in enumerate(TAGS):
        im.paste(Image.open(f"{FR}/{t}_f{k:04d}.png").convert("RGB").crop(CROP).resize((W, H), Image.LANCZOS), (i * W, 88))
        d.text((i * W + 10, 52), lab, font=FS, fill=col)
    d.text((14, 8), "骨架彎曲高斯突出：淡化修正（大腿破洞、腋下殘點）", font=F, fill=(255, 255, 255))
    s = f"第 {k} 幀 ・ {anim(k)} ・ 0.5 倍速"; d.text((1920 - 14 - d.textlength(s, font=FS), 12), s, font=FS, fill=(255, 220, 120))
    d.text((14, im.size[1] - 34), "每欄：左 ashin 3DGS（SH）、右 ashin 3DGS PBR；Unreal 測試專案實錄（同一場景只切換外掛設定）", font=FS, fill=(255, 255, 255))
    return im
n = 0
for k in ks:
    im = frame(k)
    for _ in range(2): im.save(f"{OUT}/v{n:05d}.png"); n += 1
subprocess.run([FF, "-loglevel", "error", "-y", "-framerate", "15", "-i", f"{OUT}/v%05d.png", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-crf", "20", "-movflags", "+faststart", f"{S}/fade_v2_compare.mp4"], check=True)
for k in (40, 180):
    if k in ks: frame(k).save(f"{S}/fade_v2_f{k:04d}.jpg", quality=90)
print(len(ks), "frames,", n / 15, "s")
