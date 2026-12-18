"""2026-12-18: all 8 motions, 4 people side by side (SH skeleton files, fade off = production). Deletes frames after encoding."""
import os, json, subprocess, shutil
from PIL import Image, ImageDraw, ImageFont
W0 = "/mnt/d/fbody_3dgs/ue_rm_test/work"; S = W0 + "/motion_allmo"; OUT = W0 + "/allmo_video"
FF = "/home/jerrysun900406/miniconda3/envs/lyra2/bin/ffmpeg"
os.makedirs(OUT, exist_ok=True)
F = ImageFont.truetype("/mnt/c/Windows/Fonts/msjhbd.ttc", 28); FS = ImageFont.truetype("/mnt/c/Windows/Fonts/msjh.ttc", 20)
PEOPLE = [("ashin", "阿信：手臂貼身"), ("feng", "鳳小岳：手臂張開＋雙腳分開"), ("snowbaby", "蔡瑞雪：手臂微張、寬褲"), ("child", "小孩：T-pose、洋裝")]
PEOPLE = [p for p in PEOPLE if os.path.exists(f"{S}/done_{p[0]}.txt")]
MN = {"arm_gesture": "手勢", "dance_turn": "跳舞轉身", "fight_stance": "格鬥", "floor_move": "地板動作", "idle": "待機",
      "kick": "踢腿", "run_e1b": "跑步", "walk_turn": "走路轉身"}
metas = {k: json.load(open(f"{S}/meta_{k}.json")) for k, _ in PEOPLE}
T = min(m["total"] for m in metas.values()); segs = metas[PEOPLE[0][0]]["segs"]; mot = metas[PEOPLE[0][0]]["motions"]
tw = 1920 // len(PEOPLE); th = int(720 * tw / 640); n = 0
for k in range(0, T, 2):
    im = Image.new("RGB", (1920, 92 + th + 40), (0, 0, 0)); d = ImageDraw.Draw(im)
    for j, (key, lab) in enumerate(PEOPLE):
        c = [f"{S}/{key}_SH_f{i:04d}.png" for i in sorted(range(0, T, 2), key=lambda i: (abs(i - k), i))]
        p = next((x for x in c if os.path.exists(x)), None)
        if p: im.paste(Image.open(p).convert("RGB").crop((320, 0, 960, 720)).resize((tw, th)), (j * tw, 92))
        d.text((j * tw + 10, 58), lab, font=FS, fill=(255, 255, 255))
    m = max(i for i, s0 in enumerate(segs) if k >= s0)
    d.text((16, 10), f"SH 骨架檔全動作測試：{MN.get(mot[m], mot[m])}（正式版外掛行為，無淡化）", font=F, fill=(255, 255, 255))
    t = f"第 {k} 幀 ・ 0.5 倍速"; d.text((1904 - d.textlength(t, font=FS), 14), t, font=FS, fill=(255, 220, 120))
    d.text((16, im.size[1] - 32), "Unreal 測試專案；Directional Light 6 lux、俯角 35°；動作：Mixamo 8 個測試動作，依序播放", font=FS, fill=(255, 255, 255))
    im.save(f"{OUT}/v{n:05d}.png"); n += 1
mp4 = f"{OUT}/allmo_sh.mp4"
subprocess.run([FF, "-loglevel", "error", "-y", "-framerate", "15", "-i", f"{OUT}/v%05d.png", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-crf", "20", "-movflags", "+faststart", mp4], check=True)
for i, s0 in enumerate(segs):   # one still per motion (a little into it)
    shutil.copy(f"{OUT}/v{min(n - 1, (s0 + 40) // 2):05d}.png", f"{OUT}/allmo_{mot[i]}.png")
for f in os.listdir(OUT):
    if f.startswith("v") and f.endswith(".png"): os.remove(f"{OUT}/{f}")
for f in os.listdir(S):
    if f.endswith(".png") and "_f" in f: os.remove(f"{S}/{f}")
print(mp4, n, "frames", [p for p, _ in PEOPLE])
