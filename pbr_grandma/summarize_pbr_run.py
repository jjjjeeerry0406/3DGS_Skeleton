"""Collect one MatSpray 3DGS-PBR run into <run>/summary.json (input for the modeling-record slide deck).

python summarize_pbr_run.py --id 21285 --run <P>/<id>_run --name grandma_21285 [--log matspray.log]
Times: rgba_input from timings.txt; MatSpray's main steps from the "[HH:MM:SS] == [n/4]" lines of its log;
its sub-steps (DiffusionRenderer / 3DGS / material + relight) from output file times.
PSNR: 3DGS train PSNR at the last geometry iteration and PBR PSNR at the last iteration (train.py log lines),
plus eval_render.py's PSNR inside the mask, hole and floater rates.
"""
import argparse
import datetime as dt
import glob
import json
import os
import re

p = argparse.ArgumentParser()
p.add_argument("--id", required=True)
p.add_argument("--run", required=True)
p.add_argument("--name", required=True)
p.add_argument("--log", help="MatSpray console log (default <run>/matspray.log)")
p.add_argument("--note", default="")
args = p.parse_args()
R, MS = args.run, os.path.expanduser("~/MatSpray")
log = open(args.log or f"{R}/matspray.log", errors="ignore").read()
day = dt.date.fromtimestamp(os.path.getmtime(args.log or f"{R}/matspray.log"))

# main steps
steps = [(m[2], m[1]) for m in re.finditer(r"^\[(\d\d:\d\d:\d\d)\] == \[(\d)/4\]", log, re.M)]
end_m = re.findall(r"^\[(\d\d:\d\d:\d\d)\]", log, re.M)
t = lambda hms: dt.datetime.combine(day, dt.time.fromisoformat(hms))
marks = [(n, t(h)) for n, h in steps] + [("end", t(end_m[-1]))]
secs = {}
for (n, a), (_, b) in zip(marks, marks[1:]):
    d = (b - a).total_seconds()
    secs[n] = d + 86400 if d < 0 else d
names = {"1": "prep", "2": "colmap", "3": "train", "4": "collect"}
stages = {names[k]: round(v, 1) for k, v in secs.items()}

# sub-steps of "train" from file times
out = f"{MS}/output/{args.name}"
ck = sorted(glob.glob(f"{out}/3dgs/chkpnt*.pth"), key=lambda f: int(re.findall(r"(\d+)", os.path.basename(f))[0]))
gs_start = min(os.path.getmtime(f) for f in glob.glob(f"{out}/3dgs/*") if not f.endswith(".pth") and "eval_render" not in f)
# 2026-12-17: count back from the log mtime (= run end) so runs crossing midnight give no negative sub-steps
log_end = os.path.getmtime(args.log or f"{R}/matspray.log")
train_start = log_end - secs.get("3", 0) - secs.get("4", 0) if "3" in secs else None
sub = {}
if train_start and ck:
    gs_end = os.path.getmtime(ck[-1])
    train_end = train_start + secs.get("3", 0)
    sub = {"diffusion_renderer": round(gs_start - train_start, 1), "gs_geometry": round(gs_end - gs_start, 1),
           "material_relight_export": round(train_end - gs_end, 1)}

# PSNR
it = [(int(m[1]), float(m[2]), float(m[3])) for m in
      re.finditer(r"\[ITER (\d+)\] Evaluating train: L1 [\d.e-]+ PSNR ([\d.]+) PSNR_PBR ([\d.]+)", log)]
gs_iters = int((re.search(r"GS_ITERS=(\d+)", log) or [0, 0])[1])
gs_psnr = next((x for i, x, _ in it if i == gs_iters), None)
pbr_last = it[-1] if it else None
ev = open(f"{R}/eval_summary.txt").read() if os.path.exists(f"{R}/eval_summary.txt") else ""
num = lambda pat: (lambda m: float(m[1]) if m else None)(re.search(pat, ev))
meta = glob.glob(f"{os.path.dirname(os.path.dirname(R))}/pbr_grandma/{args.id}/*_metadata.json") or \
       glob.glob(os.path.join(os.path.dirname(R), args.id, "*_metadata.json"))
md = json.load(open(meta[0])) if meta else {}
timings = {l.split()[0]: float(l.split()[1]) for l in open(f"{R}/timings.txt") if l.strip() and not l.startswith("#")} \
    if os.path.exists(f"{R}/timings.txt") else {}

s = {
    "id": args.id, "method": "MatSpray 3DGS-PBR (hybrid)", "summarized_at": dt.datetime.now().isoformat(timespec="minutes"),
    "note": args.note,
    "registered": list((re.search(r"註冊成功 (\d+) / (\d+)", log) or re.search("(x)?(x)?", "")).groups()),
    "gs_iters": gs_iters, "merger_iters": int((re.search(r"MERGER_ITERS=(\d+)", log) or [0, 0])[1]),
    "stages_s": {**({"rgba_input": round(timings["rgba_input"], 1)} if "rgba_input" in timings else {}), **stages},
    "train_substeps_s": sub,
    "total_s": round(sum(stages.values()) + timings.get("rgba_input", 0), 1),
    "psnr": {"gs_train": gs_psnr, "pbr_train_last": pbr_last[2] if pbr_last else None,
             "pbr_last_iter": pbr_last[0] if pbr_last else None,
             "eval_mask_mean": num(r"遮罩內 PSNR 平均 ([\d.]+)"), "eval_mask_min": num(r"遮罩內 PSNR 平均 [\d.]+\s+最低 ([\d.]+)"),
             "hole_pct": num(r"破洞率\s+平均 ([\d.]+)%"), "floater_pct": num(r"floater 率 平均 ([\d.]+)%")},
    "gaussians": md.get("num_gaussians") or md.get("gaussians") or md.get("count"),
    "metadata": md,
}
json.dump(s, open(f"{R}/summary.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps({k: v for k, v in s.items() if k != "metadata"}, ensure_ascii=False, indent=1))
