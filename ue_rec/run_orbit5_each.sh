#!/usr/bin/env bash
# 2026-12-17: one Unreal session per person (3 models each), the script quits the editor after its shots.
W=/mnt/d/fbody_3dgs/ue_rm_test/work; S=$W/pbr_light_orbit5; P=/mnt/d/fbody_3dgs/ue_rm_test/ms_3dgs_pbr
EXE=/mnt/d/Unreal_project/u5.7/UE_5.7/Engine/Binaries/Win64/UnrealEditor.exe
log(){ echo "[$(date '+%T')] $*"; }
alive(){ powershell.exe -NoProfile -Command "(Get-CimInstance Win32_Process -Filter \"name='UnrealEditor.exe'\" | ? { \$_.CommandLine -like '*rec_orbit5_*' }).ProcessId" 2>/dev/null | tr -d '\r' | grep -E '^[0-9]+$'; }
for p in snowbaby feng child ashin g21285; do
  [ -f $S/done_$p.txt ] && { log "$p already done"; continue; }
  [ -d $P/Saved/Autosaves ] && mv $P/Saved/Autosaves $P/Saved/Autosaves_old_20261217_$(date +%H%M%S)
  log "launch $p"; ( $EXE 'D:\fbody_3dgs\ue_rm_test\ms_3dgs_pbr\ms_3dgs_pbr.uproject' "-ExecCmds=py D:/fbody_3dgs/ue_rm_test/work/rec_orbit5_$p.py" > /dev/null 2>&1 & )
  sleep 90; t0=$(date +%s)
  while [ ! -f $S/done_$p.txt ] && [ -n "$(alive)" ] && [ $(( $(date +%s) - t0 )) -lt 5400 ]; do sleep 30; done
  log "$p: done=$( [ -f $S/done_$p.txt ] && echo yes || echo NO ) shots=$(ls $S | grep -c "^${p}_")"
  for i in $(seq 1 20); do [ -z "$(alive)" ] && break; sleep 15; done
  pid=$(alive); [ -n "$pid" ] && { log "force close $pid (own rec_orbit5 session)"; powershell.exe -NoProfile -Command "Stop-Process -Id $pid -Force"; sleep 10; }
done
ls $S/done_*.txt | wc -l | grep -q '^5$' && echo 5 > $S/done.txt && log ALL_PEOPLE_DONE
