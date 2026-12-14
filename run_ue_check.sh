#!/usr/bin/env bash
# [UE check] Look at a finished 3DGS / 3DGS-PBR .ply in the Unreal project ms_3dgs_pbr (GaussianSplatting plugin).
# Standalone: it does no modeling. Imports the .ply as /Game/fbody_check/<name>, stands it upright, and saves
# orbit screenshots in PBR mode (lit by one 600 lux Directional Light) and SH mode, plus a contact sheet.
# Close the Unreal editor before running (the project is opened by this script).
# Usage: ~/fbody_3dgs/run_ue_check.sh <model.ply on D:> <up.txt (MatSpray orbit_cameras_up.txt)> [views=8]
# Output: <ply dir>/ue_check_<ply name>/{pbr,sh}_NN.png, sheet.jpg, ue.log
set -eo pipefail
PLY=${1:?usage: run_ue_check.sh <model.ply> <up.txt> [views]}
UP=${2:?need the up-vector file (MatSpray output/<name>/mlp_*/orbit_cameras_up.txt)}
VIEWS=${3:-8}
UE=/mnt/d/Unreal_project/u5.7/UE_5.7
PROJ=$UE/ms_3dgs_pbr/ms_3dgs_pbr.uproject
NAME=$(basename "$PLY" .ply)
OUT=$(dirname "$(realpath "$PLY")")/ue_check_$NAME
WORK=/mnt/d/fbody_3dgs/ue_check            # UE (Windows) must be able to read the script and config
case $(realpath "$PLY") in /mnt/[a-z]/*) ;; *) echo "put the .ply on a Windows drive (/mnt/d/...)"; exit 1;; esac
if /mnt/c/Windows/System32/tasklist.exe 2>/dev/null | grep -qi "UnrealEditor"; then echo "close Unreal Editor first"; exit 1; fi
mkdir -p "$WORK" "$OUT"
cp ~/fbody_3dgs/ue_check/ue_check_gs.py "$WORK/"

# rotation (model up -> UE +Z) and robust person bounds, using the plugin's import mapping UE = 100*(z, x, -y)
~/miniconda3/envs/fastgs/bin/python - "$PLY" "$UP" "$OUT" "$NAME" "$VIEWS" "$WORK/cfg_$NAME.json" <<'EOF'
import json, subprocess, sys
import numpy as np
from plyfile import PlyData
ply, up, out, name, views, cfg = sys.argv[1:]
v = PlyData.read(ply).elements[0].data
P = 100 * np.stack([v["z"], v["x"], -v["y"]], 1).astype(np.float64)
P = P[1 / (1 + np.exp(-v["opacity"])) > 0.5]
u = np.array([float(x) for x in open(up).read().replace(",", " ").split()])
u = np.array([u[2], u[0], -u[1]]); u /= np.linalg.norm(u)
z = np.array([0, 0, 1.0])
ax = np.cross(u, z); s = np.linalg.norm(ax); ang = np.arctan2(s, u @ z)
ax = ax / s if s > 1e-9 else z
q = np.r_[ax * np.sin(ang / 2), np.cos(ang / 2)]
K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]])
R = np.eye(3) + np.sin(ang) * K + (1 - np.cos(ang)) * K @ K
Q = P @ R.T
lo, hi = np.percentile(Q, 0.5, 0), np.percentile(Q, 99.5, 0)
win = lambda p: subprocess.check_output(["wslpath", "-m", p], text=True).strip()
c = dict(ply=win(ply), name=name, out_dir=win(out), quat=q.tolist(), center=((lo + hi) / 2).tolist(),
         height=float(hi[2] - lo[2]), views=int(views), width=768, height_px=1024)
json.dump(c, open(cfg, "w"), indent=1)
print(json.dumps(c))
EOF

CFG_WIN=$(wslpath -m "$WORK/cfg_$NAME.json")
SCRIPT_WIN=$(wslpath -m "$WORK/ue_check_gs.py")
echo "starting Unreal Editor (first start may compile shaders for several minutes)"
"$UE/Engine/Binaries/Win64/UnrealEditor.exe" "$(wslpath -w "$PROJ")" -ExecCmds="py $SCRIPT_WIN $CFG_WIN" \
    -unattended -nosplash -nopause -log -ResX=1280 -ResY=900 -WINDOWED > /dev/null 2>&1 || true
cp "$(ls -t "$UE"/ms_3dgs_pbr/Saved/Logs/ms_3dgs_pbr*.log | head -1)" "$OUT/ue.log"   # newest: a second editor instance writes ms_3dgs_pbr_2.log
grep "\[ue_check\]\|PLYFileReader: Detected\|LogPython: Error" "$OUT/ue.log" || true

# contact sheet: row 1 PBR, row 2 SH
~/miniconda3/envs/fastgs/bin/python - "$OUT" <<'EOF'
import glob, os, sys
from PIL import Image
out = sys.argv[1]
rows = [sorted(glob.glob(f"{out}/{m}_*.png")) for m in ("pbr", "sh")]
rows = [[Image.open(f).convert("RGB") for f in r] for r in rows if r]
if not rows:
    sys.exit("no screenshots -- see ue.log")
w, h = rows[0][0].width // 3, rows[0][0].height // 3
sheet = Image.new("RGB", (w * max(map(len, rows)), h * len(rows)))
for y, r in enumerate(rows):
    for x, im in enumerate(r):
        sheet.paste(im.resize((w, h)), (x * w, y * h))
sheet.save(f"{out}/sheet.jpg", quality=90)
print("sheet:", f"{out}/sheet.jpg")
EOF
