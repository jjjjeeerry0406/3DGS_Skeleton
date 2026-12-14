#!/usr/bin/env bash
# list every model file 21314 should have; prints OK / MISSING and writes models_check.txt
W=/mnt/d/fbody_3dgs/results_21314; M=~/fbody_3dgs/mia_work
f=( "3DGS SH (人物)|$W/grandma_21314_gs.ply"
    "3DGS SH (全場景)|$W/grandma_21314_scene.ply"
    "綁骨 網格 FBX (骨架+動作+貼圖)|$W/rig_mesh/grandma_21314.fbx"
    "綁骨 網格 GLB 預覽|$W/rig_mesh/grandma_21314.glb"
    "綁骨 3DGS Blender 檔|$W/rig_3dgs/grandma_21314_gs.blend"
    "綁骨 3DGS T-pose PLY|$W/rig_3dgs/rest_lbs.ply"
    "3DGS PBR (SH+PBR 混合)|$W/grandma_21314_pbr_sh.ply" )
bad=0; : > $W/models_check.txt
for x in "${f[@]}"; do n=${x%%|*}; p=${x#*|}
  if [ -s "$p" ]; then s="OK      $(du -h "$p" | cut -f1)"; else s="MISSING"; bad=1; fi
  printf '%-8s %-32s %s\n' "${s%% *}" "$n" "$p ${s#* }" | tee -a $W/models_check.txt
done; exit $bad
