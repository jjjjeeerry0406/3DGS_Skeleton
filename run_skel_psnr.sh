#!/usr/bin/env bash
# [Check] PSNR of skeleton-file models (3DGS SH / 3DGS PBR .blend) vs the 3DGS they were rigged from.
# The .blend is exported exactly like the Unreal import (gs_blend_export.py -> gs_rest.ply, captured pose),
# mapped back to the 3DGS frame (same splat order) and rendered with the original cameras; the reference is the
# person-only 3DGS (SH: carved FastGS model; PBR: MatSpray point_cloud_pbr_sh.ply). Person-region PSNR (masks_undist).
# Usage: ~/fbody_3dgs/run_skel_psnr.sh [name ...]   (default: all 7)   Output: D:\fbody_3dgs\skel_psnr\<name>\
set -o pipefail
G=~/fbody_3dgs/gs_grandma; PB=~/fbody_3dgs/pbr_grandma; R=/mnt/d/fbody_3dgs; O=$R/skel_psnr
PY=~/miniconda3/envs/fastgs/bin/python
BL="/mnt/c/Program Files/Blender Foundation/Blender 5.2/blender.exe"
EXP=/mnt/d/Unreal_project/u5.7/UE_5.7/ms_3dgs_pbr/Plugins/GaussianSplatting/Resources/Blender/gs_blend_export.py
# name | data id | kind | .blend | carve args (optional; 2026-12-16, also used for the scene composite)
ITEMS="21285_sh|21285|sh|$R/results_21285/rig_3dgs/grandma_21285_gs.blend
21314_sh|21314|sh|$R/results_21314/rig_3dgs/grandma_21314_gs.blend
ashin_sh|ashin|sh|$R/results_ashin/rig_3dgs/ashin_gs_multi.blend
child_sh|child|sh|$R/results_child/rig_3dgs/child_gs_multi.blend
21285_v2_pbr|21285|pbr:21285_v2|$R/results_21285/rig_pbr_export_test/pbr_input.blend
ashin_pbr|ashin|pbr:ashin|$R/results_ashin/rig_pbr/ashin_pbr_multi.blend
child_pbr|child|pbr:child|$R/results_child/rig_pbr/child_pbr_dance_spin.blend
child_r30_sh|child|sh|$R/results_child/rig_3dgs_r30/child_r30_gs_multi.blend|--ratio 0.3 --strict_ratio 0.7"
echo "$ITEMS" | while IFS='|' read -r NAME ID KIND BLEND CA; do
  [ $# -gt 0 ] && [[ " $* " != *" $NAME "* ]] && continue
  W=$O/$NAME; mkdir -p "$W"; D=$G/$ID
  echo "== $NAME"
  if [ ! -f "$W/export/gs_rest.ply" ]; then
    "$BL" -b "$(wslpath -w "$BLEND")" --factory-startup --python "$(wslpath -w "$EXP")" -- --out "$(wslpath -w "$W/export")" </dev/null > "$W/export.log" 2>&1
    grep "gs_blend_export\]" "$W/export.log" | grep -iE "SH source|wrote .*gs_rest|deviation|ERROR" | cut -c1-200
  fi
  if [[ $KIND == sh ]]; then
    REF=$W/ref_person_colmap.ply
    [ -f "$REF" ] || $PY $G/carve_gs.py --scene $D --ply $G/output_fastgs_$ID/point_cloud/iteration_30000/point_cloud.ply \
        --masks $D/masks_undist --out "$REF" --keep_frame $CA > "$W/carve.log" 2>&1
  else
    REF=$PB/${KIND#pbr:}/point_cloud_pbr_sh.ply
  fi
  $PY $O/align_skel.py "$W/export/gs_rest.ply" "$REF" "$W/skel_colmap.ply" | tee "$W/align.log" || { echo "align failed"; continue; }
  # person-only renders (black background) and full scene with the person replaced (original background)
  SCENE=$G/output_fastgs_$ID/point_cloud/iteration_30000/point_cloud.ply
  SHP=$O/${ID}_sh/ref_person_colmap.ply
  [ -n "$CA" ] && SHP=$W/ref_person_colmap.ply
  [ -f "$SHP" ] || $PY $G/carve_gs.py --scene $D --ply $SCENE --masks $D/masks_undist --out "$SHP" --keep_frame > /dev/null 2>&1
  [ -f "$W/ref_scene.ply" ] || $PY $O/compose.py $SCENE "$SHP" "$REF" "$W/ref_scene.ply" | tee "$W/compose.log"
  [ -f "$W/skel_scene.ply" ] || $PY $O/compose.py $SCENE "$SHP" "$W/skel_colmap.ply" "$W/skel_scene.ply" | tee -a "$W/compose.log"
  for T in ref skel ref_scene skel_scene; do
    case $T in ref) P=$REF;; skel) P=$W/skel_colmap.ply;; *) P=$W/$T.ply;; esac
    [ -f "$W/${T}_psnr.csv" ] || $PY $G/render_gs.py --ply "$P" --scene $D --psnr --downscale 2 --masks $D/masks_undist --out "$W/$T" > "$W/$T.log" 2>&1
    echo "$T: $(grep -E "^PSNR" "$W/$T.log" | tr '\n' ' ')"
  done
done
