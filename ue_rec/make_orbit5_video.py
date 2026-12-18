"""2026-12-17 orbit5 (from make_orbit3_video.py). Light-orbit videos (one per person): SH | SH+PBR hybrid | MatSpray PBR, Unreal plugin defaults.
Deletes the per-frame images after encoding."""
import os, json, subprocess, shutil, sys
from PIL import Image, ImageDraw, ImageFont
W0 = "/mnt/d/fbody_3dgs/ue_rm_test/work"
S = W0 + "/pbr_light_orbit5"; OUT = W0 + "/orbit5_video"
FF = "/home/jerrysun900406/miniconda3/envs/lyra2/bin/ffmpeg"
os.makedirs(OUT, exist_ok=True)
F = ImageFont.truetype("/mnt/c/Windows/Fonts/msjhbd.ttc", 28)
FS = ImageFont.truetype("/mnt/c/Windows/Fonts/msjh.ttc", 22)
ROT = 180
PEOPLE = [("child", "小孩 child_r30"), ("ashin", "阿信 ashin"), ("g21285", "阿嬤 21285")]   # snowbaby/feng: motion videos (make_motion_video.py)
OLDPBR = {"ashin", "g21285"}
KINDS = [("SH", "SH 模型（SH 已隨模型旋轉）"), ("HY", "SH＋PBR 混合模型（PBR 打光）")]   # 12:20: MatSpray PBR not recorded for now
done = []
for key, name in PEOPLE:
    n = 0
    for k in range(ROT):
        ps = []
        for kd, _ in KINDS:   # a dropped screenshot (<= 4 of 180) is filled with the nearest earlier/later frame
            c = [f"{S}/{key}_{kd}_f{j:04d}.png" for j in sorted(range(ROT), key=lambda j: (abs(j - k), j))]
            ps.append(next(x for x in c if os.path.exists(x)))
            if ps[-1] != c[0]: print("filled", key, kd, k)
        im = Image.new("RGB", (1280, 92 + 720 + 40), (0, 0, 0)); d = ImageDraw.Draw(im)
        for j, (p, (_, lab)) in enumerate(zip(ps, KINDS)):
            im.paste(Image.open(p).convert("RGB").crop((320, 0, 960, 720)), (j * 640, 92))
            d.text((j * 640 + 12, 56), lab + ("（舊骨架檔，未正立）" if key in OLDPBR and j == 2 else ""), font=FS, fill=(255, 255, 255))
        d.text((16, 10), f"{name}：相機繞人物一圈（光源固定，外掛預設設定）", font=F, fill=(255, 255, 255))
        t = f"第 {k} 幀 ・ 相機方位 {k * 360 // ROT}° ・ 0.5 倍速"
        d.text((im.size[0] - 16 - d.textlength(t, font=FS), 14), t, font=FS, fill=(255, 220, 120))
        d.text((16, im.size[1] - 34), "Directional Light 6 lux、俯角 35°；拍攝照度自動（gs.CaptureIlluminance 0）；Render Mode 皆為 Auto", font=FS, fill=(255, 255, 255))
        for _ in range(2): im.save(f"{OUT}/v{n:05d}.png"); n += 1
    mp4 = f"{OUT}/light_orbit_{key}.mp4"
    subprocess.run([FF, "-loglevel", "error", "-y", "-framerate", "30", "-i", f"{OUT}/v%05d.png", "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", "-crf", "20", "-movflags", "+faststart", mp4], check=True)
    shutil.copy(f"{OUT}/v{2 * 45:05d}.png", f"{OUT}/light_orbit_{key}_poster.png")
    for f in os.listdir(OUT):
        if f.startswith("v") and f.endswith(".png"): os.remove(f"{OUT}/{f}")
    done.append((mp4, n))
    print(mp4, n, "frames", n / 30, "s")
if len(done) == len(PEOPLE):  # only the frames that went into the videos
    for f in os.listdir(S):
        if f.endswith(".png") and "_f" in f: os.remove(f"{S}/{f}")
