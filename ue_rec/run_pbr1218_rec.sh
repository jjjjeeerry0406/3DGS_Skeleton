#!/usr/bin/env bash
# 2026-12-18: after tonight's PBR training — one Unreal session per person (old vs new PBR), then the videos.
W=/mnt/d/fbody_3dgs/ue_rm_test/work; S=$W/pbr_light_pbr1218; P=/mnt/d/fbody_3dgs/ue_rm_test/ms_3dgs_pbr
EXE=/mnt/d/Unreal_project/u5.7/UE_5.7/Engine/Binaries/Win64/UnrealEditor.exe
log(){ echo "[$(date '+%F %T')] $*"; }
alive(){ powershell.exe -NoProfile -Command "(Get-CimInstance Win32_Process -Filter \"name='UnrealEditor.exe'\" | ? { \$_.CommandLine -like '*rec_pbr1218_*' }).ProcessId" 2>/dev/null | tr -d '\r' | grep -E '^[0-9]+$'; }
mkdir -p $S
for p in feng snowbaby child; do
  [ -f $S/done_$p.txt ] && { log "$p already done"; continue; }
  [ -d $P/Saved/Autosaves ] && mv $P/Saved/Autosaves $P/Saved/Autosaves_old_$(date +%Y%m%d_%H%M%S)
  log "launch $p"; ( $EXE 'D:\fbody_3dgs\ue_rm_test\ms_3dgs_pbr\ms_3dgs_pbr.uproject' "-ExecCmds=py D:/fbody_3dgs/ue_rm_test/work/rec_pbr1218_$p.py" > /dev/null 2>&1 & )
  sleep 90; t0=$(date +%s)
  while [ ! -f $S/done_$p.txt ] && [ -n "$(alive)" ] && [ $(( $(date +%s) - t0 )) -lt 7200 ]; do sleep 30; done
  log "$p: done=$( [ -f $S/done_$p.txt ] && echo yes || echo NO ) shots=$(ls $S | grep -c "^${p}_")"
  for i in $(seq 1 20); do [ -z "$(alive)" ] && break; sleep 15; done
  pid=$(alive); [ -n "$pid" ] && { log "force close $pid (own rec_pbr1218 session)"; powershell.exe -NoProfile -Command "Stop-Process -Id $pid -Force"; sleep 10; }
done
log "make videos"; ~/miniconda3/envs/mia/bin/python $W/make_pbr1218_video.py
log REC_ALL_DONE
