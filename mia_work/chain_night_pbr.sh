#!/bin/bash
# Night PBR chain (replaces the PBR halves of chain_feng_snowbaby.sh / chain_child_r30.sh, 2026-12-16 17:2x):
# start when ALL of: 19:00 reached, upright SH redo finished (FIX_DONE), no hold file (Unreal recording in progress).
# Order: snowbaby -> feng -> child_r30 (carve 30%). Each starts only if expected to end before 2026-12-17 09:00;
# a watchdog stops everything in this session at 09:00. Never runs together with other GPU jobs by design.
cd ~/fbody_3dgs
log() { echo "[$(date '+%F %T')] $*"; }
t() { local s=$(date +%s); "$@"; local rc=$?; log "$1 $2 rc=$rc $(( $(date +%s) - s ))s"; return $rc; }
DEADLINE=$(date -d "2026-12-17 09:00" +%s); START=$(date -d "2026-12-16 19:00" +%s)
HOLD=mia_work/HOLD_PBR
SID=$(ps -o sid= -p $$ | tr -d ' ')
( while [ $(date +%s) -lt $DEADLINE ]; do sleep 60; done; log "09:00 reached: stopping all modeling"; pkill -TERM -s $SID ) &
WD=$!
log "waiting for 19:00, FIX_DONE and no $HOLD"
until [ $(date +%s) -ge $START ] && grep -q FIX_DONE mia_work/fix_upright_feng_snowbaby.log && [ ! -e $HOLD ]; do sleep 30; done
NEED=17280   # first person: ashin 4.6 h + skeleton file
for S in snowbaby feng child_r30; do
  if [ $S = child_r30 ]; then GS=child; ID=child; SRC=/mnt/d/fbody_3dgs/data_child/jpg; EXTRA="TAG=r30 CARVE_ARGS=--ratio_0.3_--strict_ratio_0.7"; NEED=14400
  else GS=$S; ID=$S; SRC=/mnt/d/fbody_3dgs/data_$S/jpg; EXTRA=""; fi
  [ -f gs_grandma/result/${GS}_scene.ply ] || { log "no SH result for $S, skip"; continue; }
  if [ $(( $(date +%s) + NEED )) -gt $DEADLINE ]; then log "skip $S PBR: needs ~$((NEED/60)) min, would end after 09:00"; continue; fi
  log "== $S PBR (expected end $(date -d @$(( $(date +%s) + NEED )) '+%F %T'))"
  S0=$(date +%s)
  if [ $S = child_r30 ]; then
    t env TAG=r30 CARVE_ARGS="--ratio 0.3 --strict_ratio 0.7" SRC=$SRC GSNAME=child PNAME=$S ./run_3dgs_pbr.sh child || { log "$S PBR failed"; continue; }
  else
    t env SRC=$SRC GSNAME=$S PNAME=$S ./run_3dgs_pbr.sh $S || { log "$S PBR failed"; continue; }
  fi
  log "== $S hybrid skeleton file"
  t ./run_pbr_skel.sh $S pbr_grandma/$S > mia_work/pbr_skel_$S.log 2>&1
  tail -12 mia_work/pbr_skel_$S.log
  [ $S != child_r30 ] && NEED=$(( $(date +%s) - S0 + 600 ))
done
log ALL_DONE
kill $WD 2>/dev/null; exit 0
