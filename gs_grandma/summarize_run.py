"""Collect one run's numbers into <run>/summary.json (input for the modeling-record slide deck).

python summarize_run.py --id 21285 --work <G>/<id>_run [--note "..."]
Reads timings.txt, colmap_stats.txt, train.log, carve.log, psnr_psnr.csv in --work.
"""
import argparse
import csv
import datetime as dt
import json
import os
import re

import numpy as np

p = argparse.ArgumentParser()
p.add_argument("--id", required=True)
p.add_argument("--work", required=True)
p.add_argument("--note", default="")
args = p.parse_args()
W = args.work

stages = [(l.split()[0], float(l.split()[1])) for l in open(f"{W}/timings.txt") if l.strip() and not l.startswith("#")]


def num(pat, s):
    m = re.search(pat, s)
    return m[1] if m else None


cs = open(f"{W}/colmap_stats.txt").read()
tl = open(f"{W}/train.log", errors="ignore").read()
cl = open(f"{W}/carve.log").read()
d_in = os.path.join(os.path.dirname(os.path.abspath(W)), args.id, "input")
rows = list(csv.DictReader(open(f"{W}/psnr_psnr.csv")))
ps = np.array([float(r["psnr"]) for r in rows])
pp = np.array([float(r["psnr_person"]) for r in rows if r["psnr_person"]])
kept = re.search(r"kept (\d+) / (\d+)", cl)

s = {
    "id": args.id,
    "summarized_at": dt.datetime.now().isoformat(timespec="minutes"),
    "note": args.note,
    "stages_s": {k: round(v, 1) for k, v in stages},
    "total_s": round(sum(v for _, v in stages), 1),
    "train_loop_s": round(float(num(r"Training time: ([\d.]+)", tl) or 0), 1),
    "images": len([f for f in os.listdir(d_in) if f.lower().endswith((".jpg", ".png"))]) if os.path.isdir(d_in) else None,
    "registered": int(num(r"Registered images: (\d+)", cs) or 0),
    "sparse_points": int(num(r"Points: (\d+)", cs) or 0),
    "reproj_px": round(float(num(r"Mean reprojection error: ([\d.]+)", cs) or 0), 2),
    "scene_gaussians": int(kept[2]) if kept else None,
    "person_gaussians": int(num(r"after cleanup (\d+)", cl) or 0),
    "psnr": {"resolution": "1/2 (training)", "views": "all training views (no hold-out)",
             "mean": round(ps.mean(), 2), "min": round(ps.min(), 2), "max": round(ps.max(), 2),
             "person_mean": round(pp.mean(), 2) if len(pp) else None,
             "person_min": round(pp.min(), 2) if len(pp) else None,
             "worst": [[r["name"], float(r["psnr"])] for r in sorted(rows, key=lambda r: float(r["psnr"]))[:5]]},
}
json.dump(s, open(f"{W}/summary.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(s, ensure_ascii=False, indent=1))
