#!/bin/bash
# 260815 photos: 42/60 (snowbaby) and 44/64 (feng) are stored upside down (cameras mounted inverted, no EXIF);
# the carve "up" (mean camera up) flipped the person. Rotate those photos 180 deg, keep originals in jpg_orig,
# move the first (upside-down) results aside (*_inverted_20261216) and redo SH + rig. Must end before 19:00 (PBR).
cd ~/fbody_3dgs
log() { echo "[$(date '+%F %T')] $*"; }
t() { local s=$(date +%s); "$@"; local rc=$?; log "$1 $2 rc=$rc $(( $(date +%s) - s ))s"; return $rc; }
BL="/mnt/c/Program Files/Blender Foundation/Blender 5.2/blender.exe"
EXP=/mnt/d/Unreal_project/u5.7/UE_5.7/ms_3dgs_pbr/Plugins/GaussianSplatting/Resources/Blender/gs_blend_export.py
PY=~/miniconda3/envs/mia/bin/python
B=inverted_20261216
for S in snowbaby feng; do
  D=/mnt/d/fbody_3dgs/data_$S; R=/mnt/d/fbody_3dgs/results_$S; G=gs_grandma
  log "== $S: rotate photos"
  [ -d $D/jpg_orig ] || mv $D/jpg $D/jpg_orig
  $PY - $D <<'PY'
import json, os, sys
from PIL import Image
d = sys.argv[1]; inv = set(json.load(open(d + "/photo_orientation.json"))["inverted"]); os.makedirs(d + "/jpg", exist_ok=True)
for n in sorted(os.listdir(d + "/jpg_orig")):
    im = Image.open(f"{d}/jpg_orig/{n}")
    (im.rotate(180) if n in inv else im).save(f"{d}/jpg/{n}", quality=97, subsampling=0)
print(len(inv), "rotated of", len(os.listdir(d + "/jpg")))
PY
  log "move old results aside (*_$B)"
  for p in $G/$S $G/${S}_run $G/output_fastgs_$S mia_work/$S; do [ -e $p ] && mv $p ${p}_$B; done
  for p in $G/result/${S}_gs.ply $G/result/${S}_scene.ply; do [ -e $p ] && mv $p ${p%.ply}_$B.ply; done
  mkdir -p $R/$B && for p in $R/*; do [ "$p" != "$R/$B" ] && mv "$p" $R/$B/; done
  log "== $S SH"
  t env SRC=$D/jpg NAME=$S RING_M=1.17 ./run_3dgs.sh $S || continue
  W=mia_work/$S; mkdir -p $W; cp $G/result/${S}_gs.ply $W/${S}_gs_dance_spin.ply
  t ./run_mia.sh $W/${S}_gs_dance_spin.ply --gs --anim ~/fbody_3dgs/anims/dance_spin_2399c477.fbx > $W/mia.log 2>&1
  mkdir -p $R/rig_3dgs && cp -n $W/${S}_gs_dance_spin/* $R/rig_3dgs/ 2>/dev/null
  BB=$(ls $R/rig_3dgs/*.blend | head -1)
  t "$BL" -b "$(wslpath -w $BB)" --factory-startup --python "$(wslpath -w $EXP)" -- --out "$(wslpath -w $R/rig_3dgs/ue_export)" > $W/export.log 2>&1
  grep -E "gs_blend_export\].*(wrote|error|Error|skirt|clamp)" $W/export.log | cut -c1-200 | tail -5
  $PY ue_check/glb_joints_npy.py $R/rig_3dgs/joints.glb $W/mia_joints
  t $PY ue_check/skel_overlay.py $R/rig_3dgs/ue_export $R/skeleton_overlay_$S.png $R/rig_3dgs/normed.ply $W/mia_joints.npy $W/mia_joints_names.txt 2>&1 | grep -v -i warn | head -8
done
log FIX_DONE
