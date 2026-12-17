#!/bin/bash
# 260815 (蔡瑞雪 snowbaby = 21434, 鳳小岳 feng = 21441), requested 2026-12-16:
#  1) after the Unreal light-orbit recording finishes: 3DGS (SH) -> MIA rig (dance_spin) -> UE skeleton file
#  2) not before 19:00: 3DGS PBR (MatSpray) -> hybrid (SH+PBR) skeleton file, one person at a time (GPU)
#  No modeling after 2026-12-17 09:00: a person is started only if it is expected to end before then
#  (estimate 4.8 h = ashin 4.6 h; the second person uses the first one's measured time), and a watchdog
#  stops everything in this session at 09:00.
cd ~/fbody_3dgs
log() { echo "[$(date '+%F %T')] $*"; }
t() { local s=$(date +%s); "$@"; local rc=$?; log "$1 $2 rc=$rc $(( $(date +%s) - s ))s"; return $rc; }
BL="/mnt/c/Program Files/Blender Foundation/Blender 5.2/blender.exe"
EXP=/mnt/d/Unreal_project/u5.7/UE_5.7/ms_3dgs_pbr/Plugins/GaussianSplatting/Resources/Blender/gs_blend_export.py
PY=~/miniconda3/envs/mia/bin/python
ZIP="/mnt/d/fbody_3dgs/260815_蔡瑞雪_鳳小岳.zip"
declare -A CAP=([snowbaby]=21434 [feng]=21441)
ORDER="snowbaby feng"
# unpack (CPU only, safe during recording)
for S in $ORDER; do
  D=/mnt/d/fbody_3dgs/data_$S
  [ -d $D/jpg ] || python3 - "$ZIP" "${CAP[$S]}" "$D" <<'PY'
import zipfile, sys, os
z = zipfile.ZipFile(sys.argv[1]); cid, d = sys.argv[2], sys.argv[3]; os.makedirs(d + "/jpg", exist_ok=True)
for n in z.namelist():
    if n.startswith(f"260815/{cid}/Data/jpg/") and n.endswith(".jpg"):
        open(f"{d}/jpg/{os.path.basename(n)}", "wb").write(z.read(n))
    if n == f"260815/snapshots/{cid}.png":
        open(f"{d}/snapshot_{cid}.png", "wb").write(z.read(n))
PY
  log "$S (${CAP[$S]}): $(ls $D/jpg | wc -l) photos"
done
log "waiting for the Unreal recording to finish"
until [ -f /mnt/d/fbody_3dgs/ue_rm_test/work/pbr_light_orbit3/done.txt ]; do sleep 30; done
sleep 120
for S in $ORDER; do
  log "== $S SH"
  D=/mnt/d/fbody_3dgs/data_$S; R=/mnt/d/fbody_3dgs/results_$S
  t env SRC=$D/jpg NAME=$S RING_M=1.17 ./run_3dgs.sh $S || continue
  W=mia_work/$S; mkdir -p $W; cp gs_grandma/result/${S}_gs.ply $W/${S}_gs_dance_spin.ply
  t ./run_mia.sh $W/${S}_gs_dance_spin.ply --gs --anim ~/fbody_3dgs/anims/dance_spin_2399c477.fbx > $W/mia.log 2>&1
  mkdir -p $R/rig_3dgs && cp -n $W/${S}_gs_dance_spin/* $R/rig_3dgs/ 2>/dev/null
  B=$(ls $R/rig_3dgs/*.blend | head -1)
  t "$BL" -b "$(wslpath -w $B)" --factory-startup --python "$(wslpath -w $EXP)" -- --out "$(wslpath -w $R/rig_3dgs/ue_export)" > $W/export.log 2>&1
  grep -E "gs_blend_export\].*(deviation|wrote|error|Error|skirt|clamp)" $W/export.log | tail -6
  $PY ue_check/glb_joints_npy.py $R/rig_3dgs/joints.glb $W/mia_joints
  t $PY ue_check/skel_overlay.py $R/rig_3dgs/ue_export $R/skeleton_overlay_$S.png $R/rig_3dgs/normed.ply $W/mia_joints.npy $W/mia_joints_names.txt 2>&1 | grep -v -i warn | head -20
done
log SH_DONE
DEADLINE=$(date -d "2026-12-17 09:00" +%s)
SID=$(ps -o sid= -p $$ | tr -d ' ')
( while [ $(date +%s) -lt $DEADLINE ]; do sleep 60; done; log "09:00 reached: stopping all modeling"; pkill -TERM -s $SID ) &
WD=$!
log "waiting for 19:00 before PBR"
until [ $(date +%s) -ge $(date -d "2026-12-16 19:00" +%s) ]; do sleep 60; done
for S in $ORDER; do
  [ -f gs_grandma/result/${S}_scene.ply ] || { log "no SH result for $S, skip PBR"; continue; }
  NEED=${NEED:-17280}
  if [ $(( $(date +%s) + NEED )) -gt $DEADLINE ]; then log "skip $S PBR: needs ~$((NEED/60)) min, would end after 09:00"; continue; fi
  log "== $S PBR (expected end $(date -d @$(( $(date +%s) + NEED )) '+%F %T'))"
  S0=$(date +%s)
  t env SRC=/mnt/d/fbody_3dgs/data_$S/jpg GSNAME=$S PNAME=$S ./run_3dgs_pbr.sh $S || { log "$S PBR failed"; continue; }
  log "== $S hybrid skeleton file"
  t ./run_pbr_skel.sh $S pbr_grandma/$S > mia_work/pbr_skel_$S.log 2>&1
  tail -15 mia_work/pbr_skel_$S.log
  NEED=$(( $(date +%s) - S0 + 600 ))
done
log ALL_DONE
kill $WD 2>/dev/null; exit 0
