#!/usr/bin/env bash
# 2026-12-18: all 8 motions per SH skeleton file, one Unreal session per person; hard stop 18:30 (PBR training at 19:00).
W=/mnt/d/fbody_3dgs/ue_rm_test/work; S=$W/motion_allmo; P=/mnt/d/fbody_3dgs/ue_rm_test/ms_3dgs_pbr
EXE=/mnt/d/Unreal_project/u5.7/UE_5.7/Engine/Binaries/Win64/UnrealEditor.exe
log(){ echo "[$(date '+%F %T')] $*"; }
alive(){ powershell.exe -NoProfile -Command "(Get-CimInstance Win32_Process -Filter \"name='UnrealEditor.exe'\" | ? { \$_.CommandLine -like '*rec_allmo_*' }).ProcessId" 2>/dev/null | tr -d '\r' | grep -E '^[0-9]+$'; }
late(){ [ $(date +%H%M) -ge 1830 ]; }
mkdir -p $S
for p in feng ashin snowbaby child; do
  late && { log "18:30 reached, skip $p"; continue; }
  [ -f $S/done_$p.txt ] && { log "$p already done"; continue; }
  [ -d $P/Saved/Autosaves ] && mv $P/Saved/Autosaves $P/Saved/Autosaves_old_$(date +%Y%m%d_%H%M%S)
  log "launch $p"; ( $EXE 'D:\fbody_3dgs\ue_rm_test\ms_3dgs_pbr\ms_3dgs_pbr.uproject' "-ExecCmds=py D:/fbody_3dgs/ue_rm_test/work/rec_allmo_$p.py" > /dev/null 2>&1 & )
  sleep 90; t0=$(date +%s)
  while [ ! -f $S/done_$p.txt ] && [ -n "$(alive)" ] && [ $(( $(date +%s) - t0 )) -lt 5400 ] && ! late; do sleep 30; done
  log "$p: done=$( [ -f $S/done_$p.txt ] && echo yes || echo NO ) shots=$(ls $S | grep -c "^${p}_")"
  for i in $(seq 1 20); do [ -z "$(alive)" ] && break; sleep 15; done
  pid=$(alive); [ -n "$pid" ] && { log "force close $pid (own rec_allmo session)"; powershell.exe -NoProfile -Command "Stop-Process -Id $pid -Force"; sleep 10; }
done
log "make video"; ~/miniconda3/envs/mia/bin/python $W/make_allmo_video.py
log ALLMO_DONE
