"""2026-12-17: fade before/after video. left = before (fade off), right = after (bFadeStretchedSplats, 4 cm).
Frames were recorded every 2nd sequence frame -> 15 fps = real speed; also a 0.5x full pass + a still sheet."""
import glob, json, os, subprocess
from PIL import Image, ImageDraw, ImageFont
S = "/mnt/d/fbody_3dgs/ue_rm_test/work/fade_video"; FR = S + "/frames"; OUT = S + "/compose"
FF = "/home/jerrysun900406/miniconda3/envs/lyra2/bin/ffmpeg"
os.makedirs(OUT, exist_ok=True)
rec = json.load(open(S + "/rec.json")); an = rec["anims"]["sh"]
NAMES = {"kick": "kick（踢腿）", "arm_gesture": "arm_gesture（手臂動作）", "MM_Jump": "MM_Jump（跳躍）"}
bounds = []; t = 0
for name, n in an:
    bounds.append((t, t + n, next(v for k, v in NAMES.items() if name.startswith(k)))); t += n
def anim(k): return next(l for a, b, l in bounds if a <= k < b)
F = ImageFont.truetype("/mnt/c/Windows/Fonts/msjhbd.ttc", 30); FS = ImageFont.truetype("/mnt/c/Windows/Fonts/msjh.ttc", 24)
ks = sorted(int(os.path.basename(p)[8:12]) for p in glob.glob(FR + "/before_f*.png"))
ks = [k for k in ks if os.path.exists(f"{FR}/after_f{k:04d}.png")]
def frame(k, crop=None, speed="0.5 倍速"):
    W, H = 960, 540; im = Image.new("RGB", (1920, 90 + H + 44), (0, 0, 0)); d = ImageDraw.Draw(im)
    for i, tag in enumerate(("before", "after")):
        p = Image.open(f"{FR}/{tag}_f{k:04d}.png").convert("RGB")
        if crop: p = p.crop(crop)
        im.paste(p.resize((W, H), Image.LANCZOS), (i * W, 90))
        d.text((i * W + 16, 54), "修正前（正式版：關節截短）" if i == 0 else "修正後（＋骨頭分歧淡化 4 cm）", font=F, fill=(255, 220, 120) if i else (255, 255, 255))
    d.text((16, 8), "骨架彎曲時腋下／胯下高斯突出：淡化前後", font=F, fill=(255, 255, 255))
    s = f"第 {k} 幀 ・ {anim(k)} ・ {speed}"; d.text((1920 - 16 - d.textlength(s, font=FS), 12), s, font=FS, fill=(255, 220, 120))
    d.text((16, im.size[1] - 38), "每邊：左 ashin 3DGS（SH）、右 ashin 3DGS PBR；Unreal 測試專案實錄", font=FS, fill=(255, 255, 255))
    return im
n = 0
for k in ks:
    im = frame(k)
    for _ in range(2): im.save(f"{OUT}/v{n:05d}.png"); n += 1        # each sample (every 2nd frame) twice at 15 fps = 0.5x speed
for k in [k for k in ks if 30 <= k < 66 or k >= 150]:                 # zoom: kick + arm/jump, 0.25x
    im = frame(k, (400, 180, 1000, 518), "放大 0.25 倍速")
    for _ in range(4): im.save(f"{OUT}/v{n:05d}.png"); n += 1
subprocess.run([FF, "-loglevel", "error", "-y", "-framerate", "15", "-i", f"{OUT}/v%05d.png", "-c:v", "libx264",
                "-pix_fmt", "yuv420p", "-crf", "20", "-movflags", "+faststart", f"{S}/fade_compare.mp4"], check=True)
# poster: the frame with the biggest before/after difference
import numpy as np
best = 180 if 180 in ks else max(ks, key=lambda k: np.abs(np.asarray(Image.open(f"{FR}/before_f{k:04d}.png").convert("L"), float) - np.asarray(Image.open(f"{FR}/after_f{k:04d}.png").convert("L"), float)).mean())
frame(best, (400, 180, 1000, 518), "放大").save(f"{S}/fade_poster.jpg", quality=90)
print(len(ks), "frames,", n / 15, "s video (0.5x); poster frame", best)
