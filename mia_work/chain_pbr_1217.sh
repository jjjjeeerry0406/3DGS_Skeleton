#!/bin/bash
# 2026-12-17 night: pure MatSpray PBR for feng, snowbaby, child (user: tonight only these three; ashin/21285 later) (no hybrid), TAG p1217 (earlier results untouched), timed.
# Fixes tried in this run:
#   all   : GVM person masks for carve + PBR alpha; --matte_only (carved 3DGS no longer forced opaque -> no floor/background
#           in the training alpha = the source of feng's PBR floaters and edge halos)
#   feng  : carve ring 0.6 (right hand)   child: ring 0.8 + ratio 0.3/strict 0.7 (palms)   others: ring 0.6 (open hands)
# Per model: run_3dgs_pbr.sh (summary.json + render_eval) -> run_pbr_skel.sh (PBR skeleton file).
cd ~/fbody_3dgs
log() { echo "[$(date '+%F %T')] $*"; }
t() { local s=$(date +%s); "$@"; local rc=$?; log "$* rc=$rc $(( $(date +%s) - s ))s"; return $rc; }
P=pbr_grandma; G=gs_grandma; E=$P/tools/pbr_render_eval.py; FP=~/miniconda3/envs/fastgs/bin/python
until grep -q GVM_DONE mia_work/gvm_masks_1217.log 2>/dev/null; do sleep 60; done
log "GVM masks ready"
# baseline (previous PBR models) for the blur / PSNR comparison -- cheap, done before 19:00
mkdir -p $P/eval_before_1217
for x in "21285_v2 grandma_21285_v2" "child_r30 child_r30" "ashin ashin" "feng feng" "snowbaby snowbaby"; do
  set -- $x; t $FP $E --ply $P/$1/point_cloud_pbr_sh.ply --base ~/MatSpray/data/$2/base --out $P/eval_before_1217/$1 --save 1 20 40 \
    > $P/eval_before_1217/$1.log 2>&1
done
until [ $(date +%H%M) -ge 1900 ] || [ $(date +%F) != 2026-12-17 ]; do sleep 30; done
log "== START 19:00 run"
export TAG=p1217 RGBA_ARGS=--matte_only
run() {  # id gsname pname src carve masks_undist masks_photo
  log "== $1 PBR ($5)"
  t env GSNAME=$2 PNAME=$3 SRC=$4 CARVE_ARGS="$5" MASKS_UNDIST=$6 MASKS_PHOTO=$7 ./run_3dgs_pbr.sh $1 || { log "$1 PBR failed"; return 1; }
  cat $P/$1_p1217_run/render_eval.log | tail -1
  t ./run_pbr_skel.sh $3 $P/$1_p1217 > $P/$1_p1217_run/skel.log 2>&1 || log "$1 skeleton file failed"
}
run feng     feng            feng_p1217            /mnt/d/fbody_3dgs/data_feng/jpg     "--radius 0.6" $G/feng/masks_undist_gvm $P/gvm_photo/feng/clean
run snowbaby snowbaby        snowbaby_p1217        /mnt/d/fbody_3dgs/data_snowbaby/jpg "--radius 0.6" $G/snowbaby/masks_undist_gvm $P/gvm_photo/snowbaby/clean
run child    child           child_p1217           /mnt/d/fbody_3dgs/data_child/jpg    "--radius 0.8 --ratio 0.3 --strict_ratio 0.7" $G/child/masks_undist_gvm $P/child_masks_photo_gvm
# later: run ashin    ashin           ashin_p1217           /mnt/d/fbody_3dgs/data_ashin/jpg    "--radius 0.6" $G/ashin/masks_undist_gvm $P/gvm_photo/ashin/clean
# later: run 21285    grandma_21285   grandma_21285_p1217   /mnt/d/fbody_3dgs/data_grandma/grandma/21285/Data/jpg "--radius 0.6" $G/21285/masks_undist_gvm $P/gvm_photo/21285/clean
log ALL_DONE
