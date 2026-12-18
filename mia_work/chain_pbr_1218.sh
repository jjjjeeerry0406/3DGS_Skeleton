#!/bin/bash
# 2026-12-18 night (user approved): rerun of the failed 12/17 chain (carve_gs.py camera_tilt.csv mkdir bug, fixed 12/18).
# Pure MatSpray PBR for feng, snowbaby, child with GVM masks + --matte_only, TAG p1218 (12/17 failure logs untouched).
# After all training: Unreal test-project recording old vs new PBR (camera orbit) + videos (run_pbr1218_rec.sh).
cd ~/fbody_3dgs
log() { echo "[$(date '+%F %T')] $*"; }
t() { local s=$(date +%s); "$@"; local rc=$?; log "$* rc=$rc $(( $(date +%s) - s ))s"; return $rc; }
P=pbr_grandma; G=gs_grandma
until [ $(date +%H%M) -ge 1900 ] || [ $(date +%F) != 2026-12-18 ]; do sleep 30; done
log "== START 19:00 run"
export TAG=p1218 RGBA_ARGS=--matte_only
run() {  # id gsname pname src carve masks_undist masks_photo
  log "== $1 PBR ($5)"
  t env GSNAME=$2 PNAME=$3 SRC=$4 CARVE_ARGS="$5" MASKS_UNDIST=$6 MASKS_PHOTO=$7 ./run_3dgs_pbr.sh $1 || { log "$1 PBR failed"; return 1; }
  tail -1 $P/$1_p1218_run/render_eval.log
  t ./run_pbr_skel.sh $3 $P/$1_p1218 > $P/$1_p1218_run/skel.log 2>&1 || log "$1 skeleton file failed"
}
run feng     feng     feng_p1218     /mnt/d/fbody_3dgs/data_feng/jpg     "--radius 0.6" $G/feng/masks_undist_gvm $P/gvm_photo/feng/clean
run snowbaby snowbaby snowbaby_p1218 /mnt/d/fbody_3dgs/data_snowbaby/jpg "--radius 0.6" $G/snowbaby/masks_undist_gvm $P/gvm_photo/snowbaby/clean
run child    child    child_p1218    /mnt/d/fbody_3dgs/data_child/jpg    "--radius 0.8 --ratio 0.3 --strict_ratio 0.7" $G/child/masks_undist_gvm $P/child_masks_photo_gvm
log ALL_DONE
# Unreal only after training is finished (never share the GPU with MatSpray)
t /mnt/d/fbody_3dgs/ue_rm_test/work/run_pbr1218_rec.sh
log CHAIN_DONE
