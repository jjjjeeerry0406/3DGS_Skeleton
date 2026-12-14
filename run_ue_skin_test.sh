#!/bin/bash
# Build MyProject3 (GaussianSplatting plugin with skeleton support) and run the automated skin test.
#   run_ue_skin_test.sh <rig .blend (Windows or WSL path)> <out dir> [--no-build]
# Output: <out dir>/build.log, ue.log, report.json, *.png (anim / bones / seq shots), sheet.png
set -e
BLEND="$1"; OUT="$2"; NOBUILD="$3"
[ -z "$BLEND" ] || [ -z "$OUT" ] && { echo "usage: $0 <rig.blend> <out dir> [--no-build]"; exit 1; }
UE=/mnt/d/Unreal_project/u5.7/UE_5.7
PROJ=${GS_PROJ:-$UE/MyProject3/MyProject3.uproject}   # GS_PROJ=... to test another project
PNAME=$(basename "$PROJ" .uproject)
mkdir -p "$OUT"
if /mnt/c/Windows/System32/tasklist.exe 2>/dev/null | grep -qi "UnrealEditor"; then echo "close Unreal Editor first"; exit 1; fi
[[ "$BLEND" == /mnt/* ]] && BLEND=$(wslpath -m "$BLEND")
BLEND=${BLEND//\\//}

if [ "$NOBUILD" != "--no-build" ]; then
  echo "[$(date +%T)] building ${PNAME}Editor"
  /mnt/c/Windows/System32/cmd.exe /c "$(wslpath -w $UE/Engine/Build/BatchFiles/Build.bat)" ${PNAME}Editor Win64 Development \
      "-Project=$(wslpath -w $PROJ)" -WaitMutex -NoHotReloadFromIDE > "$OUT/build.log" 2>&1 || true
  if ! grep -q "Result: Succeeded\|Target is up to date" "$OUT/build.log"; then
    echo "BUILD FAILED:"; grep -E "error|Error" "$OUT/build.log" | head -40; exit 2
  fi
  echo "[$(date +%T)] build ok"
fi

WORK=$OUT/work; mkdir -p "$WORK"
cp ~/fbody_3dgs/ue_check/ue_skin_test.py "$WORK/"
cat > "$WORK/cfg.json" <<EOF
{"blend": "$BLEND", "dest": "/Game/GSSkinTest", "level": "/Game/GSSkinTest/L_SkinTest", "out_dir": "$(wslpath -m "$OUT")"}
EOF
echo "[$(date +%T)] starting Unreal Editor"
"$UE/Engine/Binaries/Win64/UnrealEditor.exe" "$(wslpath -w $PROJ)" \
    -ExecCmds="py $(wslpath -m "$WORK/ue_skin_test.py") $(wslpath -m "$WORK/cfg.json")" \
    -unattended -nosplash -nopause -log -ResX=1280 -ResY=900 -WINDOWED > /dev/null 2>&1 || true
cp "$(ls -t $(dirname "$PROJ")/Saved/Logs/${PNAME}*.log | head -1)" "$OUT/ue.log"
grep -E "\[ue_skin\]|\.blend import|GaussianSplatSkin|gs_blend_export|LogPython: Error|Error:" "$OUT/ue.log" | head -60 || true

~/miniconda3/envs/mia/bin/python - "$OUT" <<'EOF'
import glob, os, sys
from PIL import Image
out = sys.argv[1]
files = sorted(glob.glob(os.path.join(out, "*.png")))
files = [f for f in files if not f.endswith("sheet.png") and not os.path.basename(f).startswith("vid_")]
if not files: sys.exit()
ims = [Image.open(f).convert("RGB").resize((240, 270)) for f in files]
cols = 8; rows = (len(ims) + cols - 1) // cols
sheet = Image.new("RGB", (cols * 240, rows * 270), "white")
for i, im in enumerate(ims): sheet.paste(im, ((i % cols) * 240, (i // cols) * 270))
sheet.save(os.path.join(out, "sheet.png")); print("sheet", len(ims), "shots")
EOF
# demo videos from vid_<anim>_NNNN.png (capture step per animation in report.json; output plays at real speed)
~/miniconda3/envs/mia/bin/python ~/fbody_3dgs/ue_check/make_skin_videos.py "$OUT" ~/miniconda3/envs/colmap/bin/ffmpeg || true
echo "[$(date +%T)] done -> $OUT"
