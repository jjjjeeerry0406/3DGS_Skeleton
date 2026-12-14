#!/usr/bin/env bash
# Resume a run_3dgs_pbr.sh run whose MatSpray stage died AFTER the 3DGS checkpoint was written
# (e.g. a CUDA error in Spray + Neural Merger). Re-runs only: Merger + relight/orbit -> bake PLY -> normal-vis PLY
# -> generate_3dgs_pbr.py collect -> evaluation + summary -> copy to D:. DiffusionRenderer and 3DGS are reused.
# Usage: [TAG=v2] ~/fbody_3dgs/pbr_grandma/resume_after_3dgs.sh <id>
# Keep the GPU free while it runs (another CUDA job pushes it past 24 GB, which stalls and then crashes training).
set -eo pipefail
ID=${1:?usage: resume_after_3dgs.sh <id>}
P=$HOME/fbody_3dgs/pbr_grandma
OUT=$ID${TAG:+_$TAG}
RUN=$P/${OUT}_run
NAME=grandma_$OUT
WIN=/mnt/d/fbody_3dgs/results_$ID
GS_ITERS=${GS_ITERS:-70000}; MERGER_ITERS=${MERGER_ITERS:-10000}; TOTAL=$((GS_ITERS + MERGER_ITERS))
[ -f ~/MatSpray/output/$NAME/3dgs/chkpnt$GS_ITERS.pth ] || { echo "no 3DGS checkpoint for $NAME"; exit 1; }
n=1; while [ -e "$RUN/matspray_crash$n.log" ]; do n=$((n+1)); done
[ -f "$RUN/matspray.log" ] && mv "$RUN/matspray.log" "$RUN/matspray_crash$n.log"   # keep the failed log
T="$RUN/timings.txt"
stage() { local s=$(date +%s.%N); "${@:2}"; echo "$1 $(echo "$(date +%s.%N) - $s" | bc)" >> "$T"; }
cd ~/MatSpray
export DATASET=$NAME GS_ITERS PLY_MODE=both
merger() {
    MLP_ITERS=$TOTAL CKPT_ITER=$GS_ITERS MLP_SAMPLES=32 bash data/myobj/run_matspray.sh mlp relight orbit
    PLY_DIR=output/$DATASET/mlp_BaseColor_Roughness_Metallic_Deferred_diffusionrenderer_it$TOTAL/point_cloud/iteration_$TOTAL
    venv/bin/python data/myobj/bake_pbr_ply.py $PLY_DIR/point_cloud.ply
    venv/bin/python data/myobj/make_normal_vis_ply.py $PLY_DIR/point_cloud_pbr_sh.ply $PLY_DIR/point_cloud_normal_vis.ply
    python3 generate_3dgs_pbr.py --no-gui --input "$P/${OUT}_input" --output "$P/$OUT" --name $NAME \
        --model-type hybrid --mask bgcolor --scale 1.0 --fit pad --start collect
}
stage matspray_resume merger > "$RUN/matspray.log" 2>&1

CK=$(ls -v ~/MatSpray/output/$NAME/3dgs/chkpnt*.pth | tail -1)
venv/bin/python data/myobj/eval_render.py data/$NAME/base "$CK" > "$RUN/eval.log" 2>&1
cp "$(dirname "$CK")/eval_render/summary.txt" "$RUN/eval_summary.txt"
~/miniconda3/envs/mia/bin/python $P/summarize_pbr_run.py --id $OUT --run "$RUN" --name $NAME || true
mkdir -p "$WIN"
cp "$P/$OUT/point_cloud_pbr_sh.ply" "$WIN/grandma_${OUT}_pbr_sh.ply"
echo "done: $WIN/grandma_${OUT}_pbr_sh.ply"
