#!/usr/bin/env bash
# 2026-12-16: after each night PBR skeleton file (chain_night_pbr.sh), build the hybrid model (SH splats + MatSpray
# materials, pbr_fix/sh2pbr.py) next to a copy of the upright SH skeleton file, and export it once as a check. CPU only.
cd ~/fbody_3dgs
PY=~/miniconda3/envs/mia/bin/python; D=/mnt/d/fbody_3dgs; CL=mia_work/chain_night_pbr.log
BL="/mnt/c/Program Files/Blender Foundation/Blender 5.2/blender.exe"
EXP=/mnt/d/Unreal_project/u5.7/UE_5.7/ms_3dgs_pbr/Plugins/GaussianSplatting/Resources/Blender/gs_blend_export.py
log(){ echo "[$(date '+%F %T')] $*"; }
for S in snowbaby feng child_r30; do
  if [ $S = child_r30 ]; then SHR=$D/results_child/rig_3dgs_r30; SRC=$D/results_child/child_r30_gs.ply; OUT=$D/results_child/rig_shpbr_r30; B=child_r30_gs_multi.blend; NB=child_r30_shpbr_multi
  else SHR=$D/results_$S/rig_3dgs; SRC=$D/results_$S/${S}_gs.ply; OUT=$D/results_$S/rig_shpbr; B=${S}_gs_dance_spin.blend; NB=${S}_shpbr; fi
  PBX=$D/results_$S/rig_pbr/ue_export
  log "waiting for $S PBR skeleton file"
  until grep -q "^done:" mia_work/pbr_skel_$S.log 2>/dev/null || grep -qE "skip $S|$S PBR failed|ALL_DONE" $CL; do sleep 60; done
  grep -q "^done:" mia_work/pbr_skel_$S.log 2>/dev/null || { log "$S: no PBR skeleton file, skip hybrid"; continue; }
  sleep 30; log "== $S hybrid"
  mkdir -p $OUT; for f in bw.glb joints.glb joints_coarse.glb normed.ply rest_lbs.ply sample.glb; do cp $SHR/$f $OUT/; done
  cp $SHR/$B $OUT/$NB.blend
  ( cd $D/pbr_fix && $PY sh2pbr.py $SHR/ue_export $PBX $SRC $OUT/$NB.ply ) 2>&1 | tail -5
  "$BL" -b "$(wslpath -w $OUT/$NB.blend)" --factory-startup --python "$(wslpath -w $EXP)" -- --out "$(wslpath -w $OUT/ue_export)" > $OUT/export.log 2>&1
  grep -E "gs_blend_export\].*(source|PBR|wrote .*gs_rest|error|Error)" $OUT/export.log | cut -c1-220
  log "$S HYBRID_DONE"
done
log NIGHT_HYBRID_DONE
