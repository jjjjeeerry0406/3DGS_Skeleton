#!/usr/bin/env bash
# [UE sequence] Put a numbered series of 3DGS / 3DGS-PBR .ply frames (e.g. the rigged PBR run from run_rig_pbr.sh
# + rig_pbr/bake_frames_ue.py) into the Unreal project ms_3dgs_pbr as a looping "GS 4D Sequence".
# Standalone: no modeling. Creates /Game/fbody_seq/<name>/frame_NNN assets and the level
# /Game/fbody_seq/<name>/Map_<name> (auto-plays on Play; click the model to pause / resume),
# then screenshots a few frames as a check. Close the Unreal editor before running.
# Usage: ~/fbody_3dgs/run_ue_seq.sh <dir of frame_NNN.ply on D:> <up.txt> <name> [fps=30] [camera azimuth=180]
# Output: <frames dir>/../ue_seq_<name>/seq_NNN.png, sheet.jpg, ue.log
set -eo pipefail
DIR=$(realpath "${1:?usage: run_ue_seq.sh <frames dir> <up.txt> <name> [fps] [az]}")
UP=${2:?up.txt}; NAME=${3:?name}; FPS=${4:-30}; AZ=${5:-180}
UE=/mnt/d/Unreal_project/u5.7/UE_5.7
PROJ=$UE/ms_3dgs_pbr/ms_3dgs_pbr.uproject
OUT=$(dirname "$DIR")/ue_seq_$NAME
WORK=/mnt/d/fbody_3dgs/ue_check
case $DIR in /mnt/[a-z]/*) ;; *) echo "put the frames on a Windows drive (/mnt/d/...)"; exit 1;; esac
if /mnt/c/Windows/System32/tasklist.exe 2>/dev/null | grep -qi "UnrealEditor"; then echo "close Unreal Editor first"; exit 1; fi
mkdir -p "$WORK" "$OUT"
cp ~/fbody_3dgs/ue_check/ue_seq_gs.py "$WORK/"

# rotation (model up -> UE +Z) and bounds over several frames, with the plugin's import mapping UE = 100*(z, x, -y)
~/miniconda3/envs/fastgs/bin/python - "$DIR" "$UP" "$OUT" "$NAME" "$FPS" "$AZ" "$WORK/cfg_seq_$NAME.json" <<'EOF'
import glob, json, subprocess, sys
import numpy as np
from plyfile import PlyData
d, up, out, name, fps, az, cfg = sys.argv[1:]
frames = sorted(glob.glob(f"{d}/frame_*.ply"))
u = np.array([float(x) for x in open(up).read().replace(",", " ").split()])
u = np.array([u[2], u[0], -u[1]]); u /= np.linalg.norm(u)
z = np.array([0, 0, 1.0])
ax = np.cross(u, z); s = np.linalg.norm(ax); ang = np.arctan2(s, u @ z)
ax = ax / s if s > 1e-9 else z
q = np.r_[ax * np.sin(ang / 2), np.cos(ang / 2)]
K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]])
R = np.eye(3) + np.sin(ang) * K + (1 - np.cos(ang)) * K @ K
lo, hi = np.full(3, 1e9), np.full(3, -1e9)
for f in frames[:: max(1, len(frames) // 4)]:
    v = PlyData.read(f).elements[0].data
    P = 100 * np.stack([v["z"], v["x"], -v["y"]], 1).astype(np.float64)
    P = P[1 / (1 + np.exp(-v["opacity"])) > 0.5] @ R.T
    lo = np.minimum(lo, np.percentile(P, 0.5, 0)); hi = np.maximum(hi, np.percentile(P, 99.5, 0))
win = lambda p: subprocess.check_output(["wslpath", "-m", p], text=True).strip()
n = len(frames)
c = dict(frames=[win(f) for f in frames], name=name, out_dir=win(out), fps=float(fps), quat=q.tolist(),
         center=((lo + hi) / 2).tolist(), height=float(hi[2] - lo[2]), az=float(az),
         check=sorted({round(k * (n - 1) / 5) for k in range(6)}), width=768, height_px=1024)
json.dump(c, open(cfg, "w"), indent=1)
print(f"{n} frames, height {c['height']:.0f} cm, check {c['check']}")
EOF

echo "starting Unreal Editor (import of all frames + shader compile can take a while)"
"$UE/Engine/Binaries/Win64/UnrealEditor.exe" "$(wslpath -w "$PROJ")" \
    -ExecCmds="py $(wslpath -m "$WORK/ue_seq_gs.py") $(wslpath -m "$WORK/cfg_seq_$NAME.json")" \
    -unattended -nosplash -nopause -log -ResX=1280 -ResY=900 -WINDOWED > /dev/null 2>&1 || true
cp "$(ls -t "$UE"/ms_3dgs_pbr/Saved/Logs/ms_3dgs_pbr*.log | head -1)" "$OUT/ue.log"   # newest: a second editor instance writes ms_3dgs_pbr_2.log
grep "\[ue_seq\]\|LogPython: Error\|Traceback" "$OUT/ue.log" || true

~/miniconda3/envs/fastgs/bin/python - "$OUT" <<'EOF'
import glob, sys
from PIL import Image
out = sys.argv[1]
ims = [Image.open(f).convert("RGB") for f in sorted(glob.glob(f"{out}/seq_*.png"))]
if not ims:
    sys.exit("no screenshots -- see ue.log")
w, h = ims[0].width // 3, ims[0].height // 3
sheet = Image.new("RGB", (w * len(ims), h))
for x, im in enumerate(ims):
    sheet.paste(im.resize((w, h)), (x * w, 0))
sheet.save(f"{out}/sheet.jpg", quality=90)
print("sheet:", f"{out}/sheet.jpg")
EOF
