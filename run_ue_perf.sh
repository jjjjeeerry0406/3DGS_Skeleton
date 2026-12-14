#!/usr/bin/env bash
# [UE perf] Measure playback cost of a GS 4D Sequence level made by run_ue_seq.sh (editor frame time: static /
# first pass of frame switches / resident switches / 30 fps play) in the Unreal project ms_3dgs_pbr.
# Usage: ~/fbody_3dgs/run_ue_perf.sh <name used with run_ue_seq.sh> <out dir on D:>
# Output: <out>/perf.json, ue.log. Close the Unreal editor first.
set -eo pipefail
NAME=${1:?name}; OUT=${2:?out dir}
UE=/mnt/d/Unreal_project/u5.7/UE_5.7
PROJ=$UE/ms_3dgs_pbr/ms_3dgs_pbr.uproject
WORK=/mnt/d/fbody_3dgs/ue_check
if /mnt/c/Windows/System32/tasklist.exe 2>/dev/null | grep -qi "UnrealEditor"; then echo "close Unreal Editor first"; exit 1; fi
mkdir -p "$OUT" "$WORK"; cp ~/fbody_3dgs/ue_check/ue_perf_seq.py "$WORK/"
printf '{"map": "/Game/fbody_seq/%s/Map_%s", "out_dir": "%s", "cam_label": "Cam_front"}\n' "$NAME" "$NAME" "$(wslpath -m "$OUT")" > "$WORK/cfg_perf_$NAME.json"
"$UE/Engine/Binaries/Win64/UnrealEditor.exe" "$(wslpath -w "$PROJ")" \
    -ExecCmds="py $(wslpath -m "$WORK/ue_perf_seq.py") $(wslpath -m "$WORK/cfg_perf_$NAME.json")" \
    -unattended -nosplash -nopause -log -ResX=1280 -ResY=900 -WINDOWED > /dev/null 2>&1 || true
cp "$(ls -t "$UE"/ms_3dgs_pbr/Saved/Logs/ms_3dgs_pbr*.log | head -1)" "$OUT/ue.log"
grep "\[ue_perf\]\|LogPython: Error\|Traceback" "$OUT/ue.log" || true
