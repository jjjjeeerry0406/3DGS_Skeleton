#!/usr/bin/env bash
# 2026-12-17 (user approved): feng's right hand was cut by carve_gs.py's ring filter (0.45 x ring radius = 0.53 m, hand at 0.56 m).
# Re-carve with --radius 0.6 (same scene model, same masks, RING_M 1.17) -> MIA rig (MIA_UPRIGHT=1, dance_spin) -> UE export.
# New files only (suffix r60); the old feng_gs.ply / rig_3dgs are kept.
cd ~/fbody_3dgs
log(){ echo "[$(date '+%F %T')] $*"; }
BL="/mnt/c/Program Files/Blender Foundation/Blender 5.2/blender.exe"
EXP=/mnt/d/Unreal_project/u5.7/UE_5.7/ms_3dgs_pbr/Plugins/GaussianSplatting/Resources/Blender/gs_blend_export.py
PY=~/miniconda3/envs/mia/bin/python; ANIM=~/fbody_3dgs/anims/dance_spin_2399c477.fbx
G=gs_grandma; S=feng_r60; R=/mnt/d/fbody_3dgs/results_feng; W=mia_work/$S; mkdir -p $W
T0=$(date +%s)
log "== carve --radius 0.6"
~/miniconda3/envs/fastgs/bin/python $G/carve_gs.py --scene $G/feng --ply $G/output_fastgs_feng/point_cloud/iteration_30000/point_cloud.ply \
   --masks $G/feng/masks_undist --out $G/result/${S}_gs.ply --ring_m 1.17 --radius 0.6 > $W/carve.log 2>&1 || { log "carve failed"; exit 1; }
cat $W/carve.log; cp $G/result/${S}_gs.ply $R/${S}_gs.ply
log "carve $(( $(date +%s) - T0 ))s"; T1=$(date +%s)
cp $G/result/${S}_gs.ply $W/${S}_gs_dance_spin.ply
MIA_UPRIGHT=1 ./run_mia.sh $W/${S}_gs_dance_spin.ply --gs --anim $ANIM > $W/mia.log 2>&1
grep -E "MIA_UPRIGHT|Error|error" $W/mia.log | head -5
mkdir -p $R/rig_3dgs_r60 && cp -n $W/${S}_gs_dance_spin/* $R/rig_3dgs_r60/ 2>/dev/null
log "rig $(( $(date +%s) - T1 ))s"; T2=$(date +%s)
B=$(ls $R/rig_3dgs_r60/*.blend | head -1)
"$BL" -b "$(wslpath -w $B)" --factory-startup --python "$(wslpath -w $EXP)" -- --out "$(wslpath -w $R/rig_3dgs_r60/ue_export)" > $W/export.log 2>&1
grep -E "gs_blend_export\].*(wrote .*gs_rest|error|Error|clamp)" $W/export.log | cut -c1-220
log "export $(( $(date +%s) - T2 ))s"
OV_TITLE=feng_r60 $PY ue_check/skel_overlay.py $R/rig_3dgs_r60/ue_export $R/skeleton_overlay_feng_r60.png $R/rig_3dgs_r60/joints.glb 2>&1 | grep saved
log "FENG_R60_DONE total $(( $(date +%s) - T0 ))s"
