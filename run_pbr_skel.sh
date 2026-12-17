#!/usr/bin/env bash
# [3DGS PBR skeleton file] Rig a finished MatSpray 3DGS-PBR model with Make-It-Animatable and produce a .blend
# skeleton file that the Unreal plugin (UE_PBR_VIEWER) imports as a PBR model: the PBR materials
# (albedo / roughness / metallic / normal) are carried over by gs_blend_export.py from the PBR .ply placed
# next to the .blend, and the plugin lights it in real time (no per-animation relighting).
# Standalone script; reads (never rewrites) the run_3dgs_pbr.sh result.
# Usage: ~/fbody_3dgs/run_pbr_skel.sh <PNAME used with run_3dgs_pbr.sh> <pbr_grandma/<id> dir> [anim.fbx]
# Output: D:\fbody_3dgs\results_<id>\rig_pbr\<PNAME>_pbr_dance_spin.blend (+ MIA files, <PNAME>_pbr_sh.ply),
#         ...\rig_pbr\ue_export\ (what Unreal will import, for checking), skeleton_overlay_<PNAME>_pbr.png,
#         timings.txt
set -eo pipefail
PN=${1:?usage: run_pbr_skel.sh <PNAME> <pbr dir> [anim.fbx]}
PD=$(realpath "${2:?pbr dir}")
ANIM=$(realpath "${3:-$HOME/fbody_3dgs/anims/dance_spin_2399c477.fbx}")
ID=$(basename "$PD")
MLP=$(ls -d ~/MatSpray/output/$PN/mlp_* | head -1)
PBR=$PD/point_cloud_pbr_sh.ply
W=$HOME/fbody_3dgs/mia_work/${PN}_pbr
R=/mnt/d/fbody_3dgs/results_$ID/rig_pbr
STEM=${PN}_pbr_$(basename "${ANIM%.*}" | sed 's/_[0-9a-f]\{8\}$//')
BL="/mnt/c/Program Files/Blender Foundation/Blender 5.2/blender.exe"
EXP=/mnt/d/Unreal_project/u5.7/UE_5.7/ms_3dgs_pbr/Plugins/GaussianSplatting/Resources/Blender/gs_blend_export.py
PY=~/miniconda3/envs/mia/bin/python
for f in "$PBR" "$MLP/orbit_cameras_up.txt" "$ANIM"; do [ -e "$f" ] || { echo "missing $f"; exit 1; }; done
mkdir -p "$W" "$R"
T="$W/timings.txt"; : > "$T"
stage() { local s=$(date +%s.%N); "${@:2}"; echo "$1 $(echo "$(date +%s.%N) - $s" | bc)" >> "$T"; }

echo "== 1. PBR model -> plain 3DGS, up = +Y (same Gaussian order)"
stage prep ~/MatSpray/venv/bin/python ~/fbody_3dgs/rig_pbr/prep_input.py "$PBR" "$MLP/orbit_cameras_up.txt" "$W"
mv -f "$W/pbr_input.ply" "$W/$STEM.ply"
# 2026-12-16: MIA_UPRIGHT=1 = yaw-only canonicalization (Make-It-Animatable/app.py), removes the 13-31 deg body tilt
echo "== 2. MIA rig + $(basename "$ANIM")"
stage mia bash -c "MIA_UPRIGHT=1 ~/fbody_3dgs/run_mia.sh '$W/$STEM.ply' --gs --anim '$ANIM' > '$W/mia.log' 2>&1 || true"
[ -f "$W/$STEM/$STEM.blend" ] || { echo "MIA failed, see $W/mia.log"; exit 1; }
echo "== 3. copy to D: with the PBR source .ply beside the .blend"
cp -n "$W/$STEM"/* "$R/" 2>/dev/null || true
cp -n "$PBR" "$R/${PN}_pbr_sh.ply"
echo "== 4. export as Unreal will (check)"
stage export "$BL" -b "$(wslpath -w "$R/$STEM.blend")" --factory-startup --python "$(wslpath -w "$EXP")" -- --out "$(wslpath -w "$R/ue_export")" > "$W/export.log" 2>&1
grep "gs_blend_export\]" "$W/export.log" | grep -iE "source|wrote|PBR|deviation|joints" || true
echo "== 5. 3DGS + skeleton overlay"
$PY ~/fbody_3dgs/ue_check/glb_joints_npy.py "$R/joints.glb" "$W/mia_joints"
OV_TITLE="${PN} PBR" stage overlay $PY ~/fbody_3dgs/ue_check/skel_overlay.py "$R/ue_export" "/mnt/d/fbody_3dgs/results_$ID/skeleton_overlay_${PN}_pbr.png" \
    "$R/joints.glb" 2>&1 | grep -v -i warn | head -30
cp "$T" "$R/timings.txt"
echo "done: $R/$STEM.blend"
