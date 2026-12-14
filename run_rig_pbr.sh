#!/usr/bin/env bash
# [3DGS PBR + rig] Rig a finished MatSpray 3DGS-PBR model with Make-It-Animatable, pose it with an animation and
# relight every posed frame (materials stay the PBR ones; only Gaussian positions / rotations / normals move).
# Standalone script; reads (never rewrites) the run_3dgs_pbr.sh result.
# Usage: ~/fbody_3dgs/run_rig_pbr.sh <MatSpray mlp dir> <anim .fbx> <work dir>
#        env: SKIRT=0.08 (skirt weight smoothing, fraction of height; 0 = off)  CAM=75 (orbit camera index)
#             ENVS="envmap6 envmap12" (MatSpray env_map/*.exr)  FRAMES="" (subset of frame indices, default all)
#             WIN=<dir on D:> to copy the videos to
# Steps: 1 prep_input  2 MIA rig + animation  3 read bone transforms from the .blend  4 pose all frames
#        5 relight each frame per env map (fixed camera)  6 mp4 per env map + side-by-side mp4
# Output: <work>/frames/frame_NNN/point_cloud.ply (posed PBR model, MatSpray format), <work>/video/<env>.mp4,
#         <work>/video/relit_run.mp4, <work>/timings.txt
set -eo pipefail
MLP=$(realpath "${1:?usage: run_rig_pbr.sh <MatSpray mlp dir> <anim.fbx> <work dir>}")
ANIM=$(realpath "${2:?anim fbx}")
W=$(realpath -m "${3:?work dir}")
SKIRT=${SKIRT:-0.08}; CAM=${CAM:-75}; ENVS=${ENVS:-"envmap6 envmap12"}
R=$HOME/fbody_3dgs/rig_pbr
MS=$HOME/MatSpray
FF=$HOME/miniconda3/envs/lyra2/bin/ffmpeg
PLY=$(ls -d "$MLP"/point_cloud/iteration_*/point_cloud.ply | sort -V | tail -1)
UP="$MLP/orbit_cameras_up.txt"
for f in "$PLY" "$UP" "$MLP/orbit_cameras.json" "$ANIM"; do [ -e "$f" ] || { echo "missing $f"; exit 1; }; done
mkdir -p "$W"
T="$W/timings.txt"; : > "$T"
stage() { local s=$(date +%s.%N); "${@:2}"; echo "$1 $(echo "$(date +%s.%N) - $s" | bc)" >> "$T"; }
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1

echo "== 1. prepare 3DGS for MIA ($PLY)"
stage prep $MS/venv/bin/python $R/prep_input.py "$PLY" "$UP" "$W"
echo "== 2. MIA rig + $(basename "$ANIM")"
# bpy may segfault on exit after writing everything; mia_state.npz and the .blend are checked below
stage mia bash -c "$HOME/miniconda3/envs/mia/bin/python $R/mia_export.py '$W/pbr_input.ply' '$ANIM' > '$W/mia.log' 2>&1 || true"
[ -f "$W/mia_state.npz" ] && [ -f "$W/pbr_input/pbr_input.blend" ] || { echo "MIA failed, see $W/mia.log"; exit 1; }
echo "== 3. bone transforms per frame"
stage blend $HOME/miniconda3/envs/mia/bin/python $R/blend_frames.py "$W/pbr_input/pbr_input.blend" "$W/frames.npz" 2>&1 | grep -v "^Blender\|^Read blend" || true
[ -f "$W/frames.npz" ] || { echo "blend_frames failed"; exit 1; }
echo "== 4. pose the PBR model (skirt $SKIRT)"
stage pose $MS/venv/bin/python $R/pose_frames.py "$PLY" "$W" "$W/frames" "$SKIRT"

echo "== 5. relight each frame (orbit camera $CAM)"
$MS/venv/bin/python -c "
import json,sys; c=json.load(open('$MLP/orbit_cameras.json')); json.dump([c[$CAM]],open('$W/view_cameras.json','w'))"
cd $MS
relight() {
    for env in $ENVS; do
        for d in "$W"/frames/frame_*; do
            k=$(basename "$d"); k=${k#frame_}
            [ -n "$FRAMES" ] && [[ " $FRAMES " != *" $((10#$k)) "* ]] && continue
            o="$W/relit/$env/$k"
            [ -f "$o/pbr_env/frame_0.png" ] && continue
            $MS/venv/bin/python relighting.py -t neilf_deferred -co "$W/view_cameras.json" --output "$o" \
                --envmap_path env_map/$env.exr --capture_list pbr_env --sample_num 512 \
                --ply_path "$d/point_cloud.ply" --env_up=$(cat "$UP") > "$o.log" 2>&1 || { mkdir -p "$o"; echo "frame $k $env failed"; tail -3 "$o.log"; }
            echo "  $env frame $k"
        done
    done
}
mkdir -p "$W/relit"; for env in $ENVS; do mkdir -p "$W/relit/$env"; done
stage relight relight

echo "== 6. videos"
FPS=$($MS/venv/bin/python -c "import numpy as np; print(float(np.load('$W/frames.npz')['fps']))")
mkdir -p "$W/video"
ins=()
for env in $ENVS; do
    rm -rf "$W/video/_$env"; mkdir -p "$W/video/_$env"; i=0
    for f in "$W"/relit/$env/*/pbr_env/frame_0.png; do ln -s "$f" "$W/video/_$env/$(printf %04d $i).png"; i=$((i+1)); done
    # loop the in-place run cycle 4 times so the clip is long enough to watch
    $FF -y -loglevel error -stream_loop 3 -framerate "$FPS" -i "$W/video/_$env/%04d.png" -c:v libx264 -pix_fmt yuv420p -crf 18 "$W/video/$env.mp4"
    ins+=(-i "$W/video/$env.mp4")
done
n=$(echo $ENVS | wc -w)
if [ "$n" -gt 1 ]; then
    $FF -y -loglevel error "${ins[@]}" -filter_complex "hstack=inputs=$n" -c:v libx264 -pix_fmt yuv420p -crf 18 "$W/video/relit_run.mp4"
else
    cp "$W/video/$ENVS.mp4" "$W/video/relit_run.mp4"
fi
if [ -n "$WIN" ]; then mkdir -p "$WIN"; cp "$W"/video/*.mp4 "$W/timings.txt" "$WIN/"; fi
cat "$T"
echo "done -> $W/video/relit_run.mp4"
