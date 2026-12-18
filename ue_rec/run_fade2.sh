#!/usr/bin/env bash
# 2026-12-17: one Unreal session (test copy) recording the fade before/after; hard stop 18:50 so MatSpray at 19:00 has the GPU.
W=/mnt/d/fbody_3dgs/ue_rm_test/work; S=$W/fade_video2; P=/mnt/d/fbody_3dgs/ue_rm_test/ms_3dgs_pbr
EXE=/mnt/d/Unreal_project/u5.7/UE_5.7/Engine/Binaries/Win64/UnrealEditor.exe
log(){ echo "[$(date '+%T')] $*"; }
alive(){ powershell.exe -NoProfile -Command "(Get-CimInstance Win32_Process -Filter \"name='UnrealEditor.exe'\" | ? { \$_.CommandLine -like '*rec_fade2*' }).ProcessId" 2>/dev/null | tr -d '\r' | grep -E '^[0-9]+$'; }
[ -d $P/Saved/Autosaves ] && mv $P/Saved/Autosaves $P/Saved/Autosaves_old_20261217_$(date +%H%M%S)
log launch; ( $EXE 'D:\fbody_3dgs\ue_rm_test\ms_3dgs_pbr\ms_3dgs_pbr.uproject' "-ExecCmds=py D:/fbody_3dgs/ue_rm_test/work/rec_fade2.py" > /dev/null 2>&1 & )
sleep 60
while [ ! -f $S/done.txt ] && [ -n "$(alive)" ] && [ "$(date +%H%M)" -lt 1850 ]; do sleep 30; done
log "done=$( [ -f $S/done.txt ] && echo yes || echo NO ) before=$(ls $S/frames | grep -c ^before_) v1=$(ls $S/frames | grep -c ^v1_) v2=$(ls $S/frames | grep -c ^v2_)"
for i in $(seq 1 12); do [ -z "$(alive)" ] && break; sleep 10; done
pid=$(alive); [ -n "$pid" ] && { log "force close $pid (own recording session)"; powershell.exe -NoProfile -Command "Stop-Process -Id $pid -Force"; }
log END
