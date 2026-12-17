#!/bin/bash
# child rebuilt with carve ratio 30% (arms that rembg drops in 24/72 views are kept; floor band uses 70%), 2026-12-16.
# New names (old child results untouched): child_r30.
#  1) after the feng/snowbaby SH stage: carve -> MIA rig (dance_spin) -> UE skeleton file -> overlay
#  2) after the feng/snowbaby PBR stage: 3DGS PBR (TAG=r30) -> hybrid skeleton file, only if it ends before 2026-12-17 09:00
cd ~/fbody_3dgs
log() { echo "[$(date '+%F %T')] $*"; }
t() { local s=$(date +%s); "$@"; local rc=$?; log "$1 $2 rc=$rc $(( $(date +%s) - s ))s"; return $rc; }
BL="/mnt/c/Program Files/Blender Foundation/Blender 5.2/blender.exe"
EXP=/mnt/d/Unreal_project/u5.7/UE_5.7/ms_3dgs_pbr/Plugins/GaussianSplatting/Resources/Blender/gs_blend_export.py
PY=~/miniconda3/envs/mia/bin/python
G=gs_grandma; S=child_r30; R=/mnt/d/fbody_3dgs/results_child; W=mia_work/$S
export CARVE_ARGS="--ratio 0.3 --strict_ratio 0.7"
L=mia_work/chain_feng_snowbaby.log
DEADLINE=$(date -d "2026-12-17 09:00" +%s)
SID=$(ps -o sid= -p $$ | tr -d ' ')
( while [ $(date +%s) -lt $DEADLINE ]; do sleep 60; done; log "09:00 reached: stopping all modeling"; pkill -TERM -s $SID ) &
WD=$!
log "waiting for feng/snowbaby SH stage"
until grep -q "SH_DONE\|ALL_DONE" $L; do sleep 30; done
log "== $S SH (carve $CARVE_ARGS)"
mkdir -p $G/${S}_run $W
t ~/miniconda3/envs/fastgs/bin/python $G/carve_gs.py --scene $G/child --ply $G/result/child_scene.ply --masks $G/child/masks_undist \
   --out $G/result/${S}_gs.ply --ring_m 1.17 $CARVE_ARGS > $G/${S}_run/carve.log 2>&1
cat $G/${S}_run/carve.log
~/miniconda3/envs/fastgs/bin/python $G/render_gs.py --ply $G/result/${S}_gs.ply --orbit --out $G/${S}_run/orbit > /dev/null 2>&1
cp $G/result/${S}_gs.ply $R/
cp $G/result/${S}_gs.ply $W/${S}_gs_dance_spin.ply
t ./run_mia.sh $W/${S}_gs_dance_spin.ply --gs --anim ~/fbody_3dgs/anims/dance_spin_2399c477.fbx > $W/mia.log 2>&1
mkdir -p $R/rig_3dgs_r30 && cp -n $W/${S}_gs_dance_spin/* $R/rig_3dgs_r30/ 2>/dev/null
B=$(ls $R/rig_3dgs_r30/*.blend | head -1)
t "$BL" -b "$(wslpath -w $B)" --factory-startup --python "$(wslpath -w $EXP)" -- --out "$(wslpath -w $R/rig_3dgs_r30/ue_export)" > $W/export.log 2>&1
grep -E "gs_blend_export\].*(deviation|wrote|error|Error|skirt|clamp)" $W/export.log | tail -6
$PY ue_check/glb_joints_npy.py $R/rig_3dgs_r30/joints.glb $W/mia_joints
t $PY ue_check/skel_overlay.py $R/rig_3dgs_r30/ue_export $R/skeleton_overlay_$S.png $R/rig_3dgs_r30/normed.ply $W/mia_joints.npy $W/mia_joints_names.txt 2>&1 | grep -v -i warn | head -20
log SH_DONE
log "waiting for feng/snowbaby PBR stage"
until grep -q "ALL_DONE" $L || ! pgrep -f chain_feng_snowbaby.sh > /dev/null; do sleep 60; done
NEED=14400   # child PBR 3.8 h + skeleton file + margin
if [ $(( $(date +%s) + NEED )) -gt $DEADLINE ]; then log "skip $S PBR: needs ~$((NEED/60)) min, would end after 09:00"
else
  log "== $S PBR (expected end $(date -d @$(( $(date +%s) + NEED )) '+%F %T'))"
  t env TAG=r30 SRC=/mnt/d/fbody_3dgs/data_child/jpg GSNAME=child PNAME=$S ./run_3dgs_pbr.sh child && {
    log "== $S hybrid skeleton file"
    t ./run_pbr_skel.sh $S pbr_grandma/child_r30 > mia_work/pbr_skel_$S.log 2>&1
    tail -15 mia_work/pbr_skel_$S.log; }
fi
log ALL_DONE
kill $WD 2>/dev/null; exit 0
