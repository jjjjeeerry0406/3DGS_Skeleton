"""2026-12-18: old MatSpray PBR vs new p1218 PBR (GVM masks + --matte_only), camera orbits 360 deg, one video per person.
Deletes the per-frame images after encoding."""
import os, subprocess, shutil
from PIL import Image, ImageDraw, ImageFont
W0 = "/mnt/d/fbody_3dgs/ue_rm_test/work"
S = W0 + "/pbr_light_pbr1218"; OUT = W0 + "/pbr1218_video"
FF = "/home/jerrysun900406/miniconda3/envs/lyra2/bin/ffmpeg"
os.makedirs(OUT, exist_ok=True)
F = ImageFont.truetype("/mnt/c/Windows/Fonts/msjhbd.ttc", 28)
FS = ImageFont.truetype("/mnt/c/Windows/Fonts/msjh.ttc", 22)
ROT = 180
PEOPLE = [("feng", "鳳小岳 feng"), ("snowbaby", "蔡瑞雪 snowbaby"), ("child", "小孩 child")]
KINDS = [("OLD", "舊 PBR（擷取輪廓當透明度）"), ("NEW", "新 PBR 12/18（GVM 去背＋--matte_only）")]
done = []
for key, name in PEOPLE:
    if not os.path.exists(f"{S}/done_{key}.txt"): print("skip", key); continue
    kinds = [(kd, lab) for kd, lab in KINDS if any(f.startswith(f"{key}_{kd}_f") for f in os.listdir(S))]
    n = 0
    for k in range(ROT):
        ps = []
        for kd, _ in kinds:   # a dropped screenshot is filled with the nearest frame
            c = [f"{S}/{key}_{kd}_f{j:04d}.png" for j in sorted(range(ROT), key=lambda j: (abs(j - k), j))]
            ps.append(next(x for x in c if os.path.exists(x)))
            if ps[-1] != c[0]: print("filled", key, kd, k)
        im = Image.new("RGB", (1280, 92 + 720 + 40), (0, 0, 0)); d = ImageDraw.Draw(im)
        for j, (p, (_, lab)) in enumerate(zip(ps, kinds)):
            im.paste(Image.open(p).convert("RGB").crop((320, 0, 960, 720)), (j * 640, 92))
            d.text((j * 640 + 12, 56), lab, font=FS, fill=(255, 255, 255))
        d.text((16, 10), f"{name}：MatSpray PBR 新舊對照，相機繞人物一圈", font=F, fill=(255, 255, 255))
        t = f"第 {k} 幀 ・ 相機方位 {k * 360 // ROT}° ・ 0.5 倍速"
        d.text((im.size[0] - 16 - d.textlength(t, font=FS), 14), t, font=FS, fill=(255, 220, 120))
        d.text((16, im.size[1] - 34), "Unreal 測試專案、外掛預設設定；Directional Light 6 lux、俯角 35°（固定）；擷取姿勢", font=FS, fill=(255, 255, 255))
        for _ in range(2): im.save(f"{OUT}/v{n:05d}.png"); n += 1
    mp4 = f"{OUT}/pbr1218_{key}.mp4"
    subprocess.run([FF, "-loglevel", "error", "-y", "-framerate", "30", "-i", f"{OUT}/v%05d.png", "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", "-crf", "20", "-movflags", "+faststart", mp4], check=True)
    for kf in (0, 45, 90, 135):
        shutil.copy(f"{OUT}/v{2 * kf:05d}.png", f"{OUT}/pbr1218_{key}_f{kf:03d}.png")
    for f in os.listdir(OUT):
        if f.startswith("v") and f.endswith(".png"): os.remove(f"{OUT}/{f}")
    done.append(key); print(mp4, n, "frames")
    for f in os.listdir(S):   # this person's frames are in the video now
        if f.startswith(key + "_") and f.endswith(".png") and "_f" in f: os.remove(f"{S}/{f}")
print("VIDEOS", done)
