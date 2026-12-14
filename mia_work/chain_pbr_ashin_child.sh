#!/bin/bash
# After chain_ashin_child.sh (SH 3DGS + rig): 3DGS PBR (MatSpray) + PBR skeleton file for ashin, then child
# if it can finish before DEADLINE. GPU jobs run one at a time (never MIA while MatSpray trains).
cd ~/fbody_3dgs
DEADLINE=$(date -d "2026-12-15 09:00" +%s)
log() { echo "[$(date '+%F %T')] $*"; }
t() { local s=$(date +%s); "$@"; local rc=$?; log "$1 $2 rc=$rc $(( $(date +%s) - s ))s"; return $rc; }
: # (started after resume_ashin_then_pbr.sh)
log "SH chain done"
START=$(date +%s)
for S in ashin child; do
  if [ $S = child ]; then
    NEED=$(( $(date +%s) - START ))          # what ashin took
    if [ $(( $(date +%s) + NEED )) -gt $DEADLINE ]; then log "skip child PBR: ashin took ${NEED}s, would end after 09:00"; break; fi
    log "child PBR expected to end $(date -d @$(( $(date +%s) + NEED )) '+%F %T')"
  fi
  [ -f gs_grandma/result/${S}_scene.ply ] || { log "no SH result for $S, skip"; continue; }
  log "== $S PBR"
  t env SRC=/mnt/d/fbody_3dgs/data_$S/jpg GSNAME=$S PNAME=$S ./run_3dgs_pbr.sh $S || { log "$S PBR failed"; continue; }
  log "== $S PBR skeleton file"
  t ./run_pbr_skel.sh $S pbr_grandma/$S > mia_work/pbr_skel_$S.log 2>&1
  tail -25 mia_work/pbr_skel_$S.log
done
log ALL_DONE
