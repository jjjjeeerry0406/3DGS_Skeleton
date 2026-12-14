#!/bin/bash
# ashin: carve_gs.py failed on the photo name "17_r90.jpg" (fixed). Resume run_3dgs.sh from step 4
# (training output reused), then rig + export + overlay, then the PBR chain.
cd ~/fbody_3dgs
log() { echo "[$(date '+%F %T')] $*"; }
S=ashin; G=gs_grandma; DATA=$G/$S; RUN=$G/${S}_run; OUT=$G/output_fastgs_$S; T=$RUN/timings.txt
R=/mnt/d/fbody_3dgs/results_$S; PY=~/miniconda3/envs/mia/bin/python
stage() { local s=$(date +%s.%N); "${@:2}"; echo "$1 $(echo "$(date +%s.%N) - $s" | bc)" >> "$T"; }
PLY=$OUT/point_cloud/iteration_30000/point_cloud.ply
stage carve ~/miniconda3/envs/fastgs/bin/python $G/carve_gs.py --scene $DATA --ply $PLY \
    --masks $DATA/masks_undist --out $G/result/${S}_gs.ply --ring_m 1.17 > "$RUN/carve.log" 2>&1
cat "$RUN/carve.log"
~/miniconda3/envs/fastgs/bin/python $G/render_gs.py --ply $PLY --scene $DATA --psnr --downscale 2 \
    --masks $DATA/masks_undist --out "$RUN/psnr" > "$RUN/psnr.log" 2>&1
grep PSNR "$RUN/psnr.log"
$PY $G/summarize_run.py --id $S --work "$RUN"
~/miniconda3/envs/fastgs/bin/python $G/render_gs.py --ply $G/result/${S}_gs.ply --orbit --out "$RUN/orbit" > /dev/null 2>&1
mkdir -p $R && cp $G/result/${S}_gs.ply $G/result/${S}_scene.ply $R/
log "ashin SH done"
BL="/mnt/c/Program Files/Blender Foundation/Blender 5.2/blender.exe"
EXP=/mnt/d/Unreal_project/u5.7/UE_5.7/ms_3dgs_pbr/Plugins/GaussianSplatting/Resources/Blender/gs_blend_export.py
W=mia_work/$S; mkdir -p $W; cp $G/result/${S}_gs.ply $W/${S}_gs_dance_spin.ply
s=$(date +%s); ./run_mia.sh $W/${S}_gs_dance_spin.ply --gs --anim ~/fbody_3dgs/anims/dance_spin_2399c477.fbx > $W/mia.log 2>&1; log "mia $(( $(date +%s)-s ))s"
mkdir -p $R/rig_3dgs && cp -n $W/${S}_gs_dance_spin/* $R/rig_3dgs/ 2>/dev/null
s=$(date +%s); "$BL" -b "$(wslpath -w $R/rig_3dgs/${S}_gs_dance_spin.blend)" --factory-startup --python "$(wslpath -w $EXP)" -- --out "$(wslpath -w $R/rig_3dgs/ue_export)" > $W/export.log 2>&1; log "export $(( $(date +%s)-s ))s"
grep "gs_blend_export\]" $W/export.log | grep -E "snapped|wrote|deviation"
OV_TITLE=ashin $PY ue_check/skel_overlay.py $R/rig_3dgs/ue_export $R/skeleton_overlay_$S.png $R/rig_3dgs/joints.glb 2>&1 | grep -E "saved|fit"
OV_TITLE=child $PY ue_check/skel_overlay.py /mnt/d/fbody_3dgs/results_child/rig_3dgs/ue_export /mnt/d/fbody_3dgs/results_child/skeleton_overlay_child.png /mnt/d/fbody_3dgs/results_child/rig_3dgs/joints.glb 2>&1 | grep saved
log "ashin rig done"
sed -i 's/^while ! grep -q ALL_DONE.*$/: # (started after resume_ashin_then_pbr.sh)/' mia_work/chain_pbr_ashin_child.sh
./mia_work/chain_pbr_ashin_child.sh
