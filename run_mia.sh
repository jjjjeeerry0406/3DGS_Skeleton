#!/usr/bin/env bash
# [Make-It-Animatable] Auto-rig an existing 3D character (Mixamo skeleton + optional animation). Standalone script.
# Input : a mesh (.obj/.glb/.fbx) or, with --gs, a person 3DGS .ply (Y up, e.g. from run_3dgs.sh)
# Output: a folder named after the input, beside it:
#           mesh -> <name>.fbx (rig + animation + texture) and preview .glb files
#           3DGS -> <name>.blend (open in Blender >= 4.2 with util/3dgs-render-blender-addon) + rest_lbs.ply (T-pose)
# Usage : ~/fbody_3dgs/run_mia.sh <input> [--gs] [--no-anim] [--anim "data/Standard Run.fbx"] [--normal]
#         (all options are passed to Make-It-Animatable/run_headless.py)
# Note  : Blender (bpy) may segfault while exiting AFTER all files are written; the outputs are complete.
set -o pipefail
IN=${1:?usage: run_mia.sh <input mesh or 3DGS ply> [--gs] [run_headless.py options]}
shift
IN=$(realpath "$IN")
cd ~/fbody_3dgs/Make-It-Animatable
~/miniconda3/envs/mia/bin/python run_headless.py --input "$IN" "$@" 2>&1 | tee "${IN%.*}_mia.log"
OUT="${IN%.*}"
[ -d "$OUT" ] && ls -la "$OUT"
