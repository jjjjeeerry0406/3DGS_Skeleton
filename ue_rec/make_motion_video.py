"""2026-12-17: run + dance videos (front view, full body), one per person: SH | SH+PBR hybrid | MatSpray PBR, Unreal plugin defaults.
Deletes the per-frame images after encoding."""
import os, json, subprocess, shutil
from PIL import Image, ImageDraw, ImageFont
W0 = "/mnt/d/fbody_3dgs/ue_rm_test/work"
S = W0 + "/motion_orbit5"; OUT = W0 + "/motion_video"
FF = "/home/jerrysun900406/miniconda3/envs/lyra2/bin/ffmpeg"
os.makedirs(OUT, exist_ok=True)
F = ImageFont.truetype("/mnt/c/Windows/Fonts/msjhbd.ttc", 28)
FS = ImageFont.truetype("/mnt/c/Windows/Fonts/msjh.ttc", 22)
PEOPLE = [("snowbaby", "蔡瑞雪 snowbaby"), ("feng", "鳳小岳 feng")]
KINDS = [("SH", "SH 模型")]   # 12:20: SH only for now
MNAME = {"run_standard": "跑步", "dance_groove": "跳舞"}
done = []
for key, name in PEOPLE:
    meta = json.load(open(f"{S}/meta_{key}.json")); T = meta["total"]; segs = meta["segs"]; mot = meta["motions"]
    n = 0
    for k in range(T):
        ps = []
        for kd, _ in KINDS:   # a dropped screenshot is filled with the nearest frame
            c = [f"{S}/{key}_{kd}_f{j:04d}.png" for j in sorted(range(T), key=lambda j: (abs(j - k), j))]
            ps.append(next(x for x in c if os.path.exists(x)))
            if ps[-1] != c[0]: print("filled", key, kd, k)
        im = Image.new("RGB", (max(640 * len(KINDS), 1280), 92 + 720 + 40), (0, 0, 0)); d = ImageDraw.Draw(im)
        for j, (p, (_, lab)) in enumerate(zip(ps, KINDS)):
            im.paste(Image.open(p).convert("RGB").crop((320, 0, 960, 720)), (j * 640, 92))
            d.text((j * 640 + 12, 56), lab, font=FS, fill=(255, 255, 255))
        m = max(i for i, s0 in enumerate(segs) if k >= s0)
        d.text((16, 10), f"{name}：{MNAME.get(mot[m], mot[m])}（正面、全身，外掛預設設定）", font=F, fill=(255, 255, 255))
        t = f"第 {k} 幀 ・ 0.5 倍速"
        d.text((im.size[0] - 16 - d.textlength(t, font=FS), 14), t, font=FS, fill=(255, 220, 120))
        d.text((16, im.size[1] - 34), "Directional Light 6 lux、俯角 35°（固定）；Render Mode Auto；動作：Mixamo 跑步、跳舞", font=FS, fill=(255, 255, 255))
        for _ in range(2): im.save(f"{OUT}/v{n:05d}.png"); n += 1
    mp4 = f"{OUT}/motion_{key}.mp4"
    subprocess.run([FF, "-loglevel", "error", "-y", "-framerate", "30", "-i", f"{OUT}/v%05d.png", "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", "-crf", "20", "-movflags", "+faststart", mp4], check=True)
    shutil.copy(f"{OUT}/v{2 * min(T - 1, segs[-1] + 30):05d}.png", f"{OUT}/motion_{key}_poster.png")
    for f in os.listdir(OUT):
        if f.startswith("v") and f.endswith(".png"): os.remove(f"{OUT}/{f}")
    done.append((mp4, n)); print(mp4, n, "frames", n / 30, "s")
if len(done) == len(PEOPLE):
    for f in os.listdir(S):
        if f.endswith(".png") and "_f" in f: os.remove(f"{S}/{f}")
