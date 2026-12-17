#!/usr/bin/env bash
# 2026-12-16: carve_gs.py now rotates SH bands 1-3 with the carve rotation. Re-carve snowbaby, feng, child_r30
# (positions identical), re-export the upright skeleton files, child_r30 multi-anim blend, child_r30 skeleton PSNR,
# orbit renders. Old files kept with suffix _shunrot_20261216.
cd ~/fbody_3dgs
G=gs_grandma; FPY=~/miniconda3/envs/fastgs/bin/python; PY=~/miniconda3/envs/mia/bin/python
BL="/mnt/c/Program Files/Blender Foundation/Blender 5.2/blender.exe"
EXP=/mnt/d/Unreal_project/u5.7/UE_5.7/ms_3dgs_pbr/Plugins/GaussianSplatting/Resources/Blender/gs_blend_export.py
log(){ echo "[$(date '+%F %T')] $*"; }
fix(){ # name scene-dir scene-ply results-dir rig-dir carve-args
  S=$1; D=$2; SC=$3; R=$4; RD=$5; CA=$6
  log "== $S"
  mv $G/result/${S}_gs.ply $G/result/${S}_gs_shunrot_20261216.ply
  $FPY $G/carve_gs.py --scene $D --ply $SC --masks $D/masks_undist --out $G/result/${S}_gs.ply --ring_m 1.17 $CA > $G/${S}_run/carve_shrot.log 2>&1
  grep -E "after cleanup|rotated SH" $G/${S}_run/carve_shrot.log
  $PY -c "
from plyfile import PlyData; import numpy as np
a=PlyData.read('$G/result/${S}_gs_shunrot_20261216.ply')['vertex']; b=PlyData.read('$G/result/${S}_gs.ply')['vertex']
print('positions identical:', len(a)==len(b) and max(float(np.abs(a[k]-b[k]).max()) for k in 'xyz')==0)"
  mv $R/${S}_gs.ply $R/${S}_gs_shunrot_20261216.ply; cp $G/result/${S}_gs.ply $R/
  mv $RD/ue_export $RD/ue_export_shunrot_20261216
  B=$(ls $RD/*_dance_spin.blend | head -1)
  "$BL" -b "$(wslpath -w $B)" --factory-startup --python "$(wslpath -w $EXP)" -- --out "$(wslpath -w $RD/ue_export)" > mia_work/$S/export_shrot.log 2>&1
  grep -E "gs_blend_export\].*(SH source|wrote .*gs_rest|rotat|error|Error)" mia_work/$S/export_shrot.log | cut -c1-220
  mkdir -p $G/${S}_run/orbit_shunrot_20261216; mv $G/${S}_run/orbit_az*.png $G/${S}_run/orbit_shunrot_20261216/
  $FPY $G/render_gs.py --ply $G/result/${S}_gs.ply --orbit --out $G/${S}_run/orbit > /dev/null 2>&1
  ls $G/${S}_run/orbit_az*.png | wc -l
}
fix snowbaby $G/snowbaby $G/result/snowbaby_scene.ply /mnt/d/fbody_3dgs/results_snowbaby /mnt/d/fbody_3dgs/results_snowbaby/rig_3dgs ""
fix feng $G/feng $G/result/feng_scene.ply /mnt/d/fbody_3dgs/results_feng /mnt/d/fbody_3dgs/results_feng/rig_3dgs ""
fix child_r30 $G/child $G/result/child_scene.ply /mnt/d/fbody_3dgs/results_child /mnt/d/fbody_3dgs/results_child/rig_3dgs_r30 "--ratio 0.3 --strict_ratio 0.7"
log "== child_r30 multi-anim blend"
R=/mnt/d/fbody_3dgs/results_child/rig_3dgs_r30
( cd Make-It-Animatable && timeout 1500 $PY ~/fbody_3dgs/ue_check/add_anims.py $R/child_r30_gs_dance_spin.blend $R/child_r30_gs_multi.blend /mnt/d/fbody_3dgs/anims/more/*.fbx ) > mia_work/child_r30/add_anims_upright.log 2>&1
grep -E "^added|^saved" mia_work/child_r30/add_anims_upright.log | tail -3
log "== child_r30 skeleton PSNR"
P=/mnt/d/fbody_3dgs/skel_psnr/child_r30_sh; mv $P ${P}_failed_20261216; mkdir -p $P
cp /mnt/d/fbody_3dgs/skel_psnr/child_r30_sh_tilt_20261216/{ref_person_colmap.ply,ref.log,ref_psnr.csv,ref_scene.ply,ref_scene.log,ref_scene_psnr.csv,carve.log} $P/
./run_skel_psnr.sh child_r30_sh
log SHROT_DONE
