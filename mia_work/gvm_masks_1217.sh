#!/usr/bin/env bash
# 2026-12-17: GVM person masks for tonight's PBR run (fix for background/floor kept in the PBR training alpha).
#   distorted photos  -> pbr_grandma/gvm_photo/<id>/clean        (make_rgba_input --rembg)
#   undistorted views -> gs_grandma/<id>/masks_undist_gvm         (carve_gs --masks)
# gvm_clean keeps only GVM components touching the largest rembg component (drops bystanders / light stands).
M=/mnt/d/fbody_3dgs/mask_test; G=~/fbody_3dgs/gs_grandma; P=~/fbody_3dgs/pbr_grandma
gvm() { GVM_SIZE=512 GVM_MAX=768 ~/miniconda3/envs/gvm/bin/python -u $M/run_gvm.py "$1" "$2" 2>&1 | grep -E "jpg|Error" | tail -n 1; }
clean() { ~/miniconda3/envs/mia/bin/python $M/gvm_clean.py "$1" "$2" "$3" | tail -n 1; }
declare -A SRC=([21285]=/mnt/d/fbody_3dgs/data_grandma/grandma/21285/Data/jpg [ashin]=/mnt/d/fbody_3dgs/data_ashin/jpg
                [feng]=/mnt/d/fbody_3dgs/data_feng/jpg [snowbaby]=/mnt/d/fbody_3dgs/data_snowbaby/jpg)
declare -A BASE=([21285]=$P/21285_v2/masks_photo [ashin]=$P/ashin/masks_photo [feng]=$P/feng/masks_photo [snowbaby]=$P/snowbaby/masks_photo)
for id in feng snowbaby ashin 21285; do
  echo "[$(date +%T)] $id photos"; gvm "${SRC[$id]}" $P/gvm_photo/$id/raw; clean "${BASE[$id]}" $P/gvm_photo/$id/raw $P/gvm_photo/$id/clean
  echo "[$(date +%T)] $id undist"; gvm $G/$id/images $G/$id/gvm_undist_raw; clean $G/$id/masks_undist $G/$id/gvm_undist_raw $G/$id/masks_undist_gvm
done
echo "[$(date +%T)] GVM_DONE"
