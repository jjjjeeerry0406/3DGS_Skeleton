"""Summarise run_ue_gpu.sh output: <out>/phases.json + csv/*.csv (one per phase, in time order) + smi.csv -> gpu.json"""
import csv, glob, json, os, statistics, sys
from datetime import datetime

out = sys.argv[1]
# WSL clock minus Windows clock (s): nvidia-smi stamps are WSL time, phases.json is Windows time
off = float(open(f"{out}/clock_offset.txt").read()) if os.path.exists(f"{out}/clock_offset.txt") else 0.0
ph = json.load(open(f"{out}/phases.json"))
files = sorted(glob.glob(f"{out}/csv/*.csv"), key=os.path.basename)  # Profile(YYYYMMDD_HHMMSS).csv
q = lambda v, p: sorted(v)[int(p * (len(v) - 1))]


def read_csv(f):
    rows = list(csv.reader(open(f, encoding="utf-8", errors="ignore")))
    hdr = [h.strip() for h in rows[0]]
    data = []
    for r in rows[1:]:
        if len(r) != len(hdr) or r[0].startswith("["):
            continue
        try:
            data.append([float(x) if x.strip() else 0.0 for x in r])
        except ValueError:
            continue
    return hdr, data


smi = []
for r in csv.reader(open(f"{out}/smi.csv")):
    try:
        t = datetime.strptime(r[0].strip(), "%Y/%m/%d %H:%M:%S.%f").timestamp()
        smi.append((t, float(r[1]), float(r[2]), float(r[3]) if r[3].strip() not in ("[N/A]", "") else 0))
    except (ValueError, IndexError):
        pass

res = {"clock_offset_s": off, "frames": ph["frames"], "splats_frame0": ph["splats_frame0"], "csv_files": len(files)}
for i, name in enumerate(ph["order"]):
    d = {}
    if i < len(files):
        hdr, data = read_csv(files[i])
        data = data[min(5, len(data) // 10):]  # drop the first rows after start
        col = lambda k: [r[hdr.index(k)] for r in data] if k in hdr else []
        for k in ("FrameTime", "GameThreadTime", "RenderThreadTime", "GPUTime", "RHIThreadTime"):
            v = col(k)
            if v:
                d[k] = {"median": statistics.median(v), "p95": q(v, 0.95), "max": max(v)}
        # per-pass GPU stats: keep the larger ones + anything from the splat plugin
        passes = {}
        for k in hdr:
            if k.startswith("GPU/"):
                v = col(k)
                m = statistics.median(v) if v else 0
                if m > 0.05 or any(s in k.lower() for s in ("gauss", "splat", "sort")):
                    passes[k] = round(m, 3)
        d["gpu_passes_median_ms"] = dict(sorted(passes.items(), key=lambda x: -x[1])[:15])
        d["rows"] = len(data)
    t0, t1 = ph["phases"][name]["t0"] + off, ph["phases"][name]["t1"] + off
    s = [x for x in smi if t0 <= x[0] <= t1]
    if s:
        d["smi"] = {"util_median": statistics.median(x[1] for x in s), "vram_mb_median": statistics.median(x[2] for x in s),
                    "vram_mb_max": max(x[2] for x in s), "power_w_median": statistics.median(x[3] for x in s), "samples": len(s)}
    d["seconds"] = t1 - t0
    res[name] = d
json.dump(res, open(f"{out}/gpu.json", "w"), indent=1)
print(json.dumps(res, indent=1))
