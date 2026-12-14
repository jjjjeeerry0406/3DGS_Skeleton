#!/usr/bin/env bash
# [UE GPU] GPU cost of playing a GS 4D Sequence level (run_ue_seq.sh) in the Unreal project ms_3dgs_pbr:
# GPU time per frame (UE CSV profiler, incl. per-pass GPU stats), render-thread time, and VRAM / GPU utilisation
# (nvidia-smi, sampled every 100 ms) for: empty scene, static, first load of all frames, 30 fps play, per-tick stepping.
# Usage: ~/fbody_3dgs/run_ue_gpu.sh <name used with run_ue_seq.sh> <out dir on D:>
# Output: <out>/gpu.json (summary), phases.json, csv/*.csv, smi.csv, ue.log. Close the Unreal editor and keep the GPU idle.
set -eo pipefail
NAME=${1:?name}; OUT=${2:?out dir}
UE=/mnt/d/Unreal_project/u5.7/UE_5.7
PROJ=$UE/ms_3dgs_pbr/ms_3dgs_pbr.uproject
CSVDIR=$UE/ms_3dgs_pbr/Saved/Profiling/CSV
WORK=/mnt/d/fbody_3dgs/ue_check
if /mnt/c/Windows/System32/tasklist.exe 2>/dev/null | grep -qi "UnrealEditor"; then echo "close Unreal Editor first"; exit 1; fi
mkdir -p "$OUT/csv" "$WORK"; cp ~/fbody_3dgs/ue_check/ue_gpu_seq.py "$WORK/"
printf '{"map": "/Game/fbody_seq/%s/Map_%s", "out_dir": "%s", "cam_label": "Cam_front"}\n' "$NAME" "$NAME" "$(wslpath -m "$OUT")" > "$WORK/cfg_gpu_$NAME.json"
touch "$OUT/.start"
# WSL and Windows clocks can drift apart; record the offset so smi samples line up with the phases
W=$(/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe -NoProfile -Command "[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()" | tr -d '\r'); L=$(date +%s%3N)
echo "scale=3; ($L - $W) / 1000" | bc > "$OUT/clock_offset.txt"
nvidia-smi --query-gpu=timestamp,utilization.gpu,memory.used,power.draw --format=csv,noheader,nounits -lms 100 > "$OUT/smi.csv" &
SMI=$!
"$UE/Engine/Binaries/Win64/UnrealEditor.exe" "$(wslpath -w "$PROJ")" \
    -ExecCmds="py $(wslpath -m "$WORK/ue_gpu_seq.py") $(wslpath -m "$WORK/cfg_gpu_$NAME.json")" \
    -unattended -nosplash -nopause -log -ResX=1280 -ResY=900 -WINDOWED -csvGpuStats > /dev/null 2>&1 || true
kill $SMI 2>/dev/null || true
cp "$(ls -t "$UE"/ms_3dgs_pbr/Saved/Logs/ms_3dgs_pbr*.log | head -1)" "$OUT/ue.log"
find "$CSVDIR" -name "*.csv" -newer "$OUT/.start" -exec cp {} "$OUT/csv/" \; 2>/dev/null || true
grep "\[ue_gpu\]\|LogPython: Error\|Traceback" "$OUT/ue.log" | cut -c1-300 || true
~/miniconda3/envs/fastgs/bin/python ~/fbody_3dgs/ue_check/summarize_gpu.py "$OUT"
