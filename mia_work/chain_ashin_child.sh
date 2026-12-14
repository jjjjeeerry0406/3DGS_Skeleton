#!/bin/bash
# ashin / child: 3DGS (SH) modeling -> MIA 3DGS rig (dance_spin) -> UE skeleton export -> 3DGS + skeleton overlay.
cd ~/fbody_3dgs
log() { echo "[$(date '+%F %T')] $*"; }
t() { local s=$(date +%s); "$@"; local rc=$?; log "$1 rc=$rc $(( $(date +%s) - s ))s"; return $rc; }
BL="/mnt/c/Program Files/Blender Foundation/Blender 5.2/blender.exe"
EXP=/mnt/d/Unreal_project/u5.7/UE_5.7/ms_3dgs_pbr/Plugins/GaussianSplatting/Resources/Blender/gs_blend_export.py
PY=~/miniconda3/envs/mia/bin/python
for S in ashin child; do
  log "== $S"
  D=/mnt/d/fbody_3dgs/data_$S; R=/mnt/d/fbody_3dgs/results_$S
  [ -d $D/jpg ] || python3 -c "import zipfile;zipfile.ZipFile('/mnt/d/fbody_3dgs/$S.zip').extractall('$D')"
  ls $D/jpg | wc -l
  t env SRC=$D/jpg NAME=$S RING_M=1.17 ./run_3dgs.sh $S || continue
  W=mia_work/$S; mkdir -p $W; cp gs_grandma/result/${S}_gs.ply $W/${S}_gs_dance_spin.ply
  t ./run_mia.sh $W/${S}_gs_dance_spin.ply --gs --anim ~/fbody_3dgs/anims/dance_spin_2399c477.fbx > $W/mia.log 2>&1
  mkdir -p $R/rig_3dgs && cp -n $W/${S}_gs_dance_spin/* $R/rig_3dgs/ 2>/dev/null
  ls $R/rig_3dgs
  B=$(ls $R/rig_3dgs/*.blend | head -1)
  t "$BL" -b "$(wslpath -w $B)" --factory-startup --python "$(wslpath -w $EXP)" -- --out "$(wslpath -w $R/rig_3dgs/ue_export)" > $W/export.log 2>&1
  grep -E "gs_blend_export\].*(deviation|wrote|error|Error)" $W/export.log | tail -5
  $PY ue_check/glb_joints_npy.py $R/rig_3dgs/joints.glb $W/mia_joints
  t $PY ue_check/skel_overlay.py $R/rig_3dgs/ue_export $R/skeleton_overlay_$S.png $R/rig_3dgs/normed.ply $W/mia_joints.npy $W/mia_joints_names.txt 2>&1 | grep -v -i warn | head -30
done
log ALL_DONE
