#!/usr/bin/env bash
# 2026-12-17: one Unreal session per person. snowbaby/feng: run + dance, front view (rec_motion_*); child/ashin/g21285: camera orbit (rec_orbit5_*).
W=/mnt/d/fbody_3dgs/ue_rm_test/work; P=/mnt/d/fbody_3dgs/ue_rm_test/ms_3dgs_pbr
EXE=/mnt/d/Unreal_project/u5.7/UE_5.7/Engine/Binaries/Win64/UnrealEditor.exe
log(){ echo "[$(date '+%T')] $*"; }
alive(){ powershell.exe -NoProfile -Command "(Get-CimInstance Win32_Process -Filter \"name='UnrealEditor.exe'\" | ? { \$_.CommandLine -like '*rec_orbit5_*' -or \$_.CommandLine -like '*rec_motion_*' }).ProcessId" 2>/dev/null | tr -d '\r' | grep -E '^[0-9]+$'; }
for job in motion:snowbaby motion:feng orbit5:child orbit5:ashin orbit5:g21285; do
  kind=${job%%:*}; p=${job#*:}
  if [ $kind = motion ]; then S=$W/motion_orbit5; scr=rec_motion_$p.py; else S=$W/pbr_light_orbit5; scr=rec_orbit5_$p.py; fi
  [ -f $S/done_$p.txt ] && { log "$p already done"; continue; }
  [ -d $P/Saved/Autosaves ] && mv $P/Saved/Autosaves $P/Saved/Autosaves_old_20261217_$(date +%H%M%S)
  log "launch $p ($kind)"; ( $EXE 'D:\fbody_3dgs\ue_rm_test\ms_3dgs_pbr\ms_3dgs_pbr.uproject' "-ExecCmds=py D:/fbody_3dgs/ue_rm_test/work/$scr" > /dev/null 2>&1 & )
  sleep 90; t0=$(date +%s)
  while [ ! -f $S/done_$p.txt ] && [ -n "$(alive)" ] && [ $(( $(date +%s) - t0 )) -lt 5400 ]; do sleep 30; done
  log "$p: done=$( [ -f $S/done_$p.txt ] && echo yes || echo NO ) shots=$(ls $S | grep -c "^${p}_")"
  for i in $(seq 1 20); do [ -z "$(alive)" ] && break; sleep 15; done
  pid=$(alive); [ -n "$pid" ] && { log "force close $pid (own recording session)"; powershell.exe -NoProfile -Command "Stop-Process -Id $pid -Force"; sleep 10; }
done
[ -f $W/motion_orbit5/done_snowbaby.txt ] && [ -f $W/motion_orbit5/done_feng.txt ] && echo 2 > $W/motion_orbit5/done.txt
n=$(ls $W/pbr_light_orbit5/done_*.txt 2>/dev/null | wc -l); [ $n -ge 3 ] && echo $n > $W/pbr_light_orbit5/done.txt
log ALL_JOBS_DONE
