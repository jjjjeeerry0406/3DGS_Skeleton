#!/usr/bin/env bash
# [3DGS PBR] Photos -> relightable 3DGS-PBR (MatSpray, hybrid = SH + albedo/roughness/metallic) for one capture.
# Standalone script: no rigging. It reads (never rewrites) the outputs of run_3dgs.sh for the same <id>:
#   gs_grandma/<id>/ (COLMAP of the original photos, undistorted masks) and gs_grandma/result/grandma_<id>_scene.ply,
#   which give a clean person-only mask per photo (the studio has light stands and bystanders that
#   MatSpray's own rembg would keep). Run run_3dgs.sh <id> first.
# Output: pbr_grandma/<id>/point_cloud_pbr_sh.ply (+ MatSpray's normal-vis PLY and relit orbit videos, kept in WSL),
#         pbr_grandma/<id>_run/summary.json (modeling time + PSNR) for the slide-deck record;
#         only the PBR .ply is copied to D:\fbody_3dgs\results_<id>\grandma_<id>_pbr_sh.ply
# Usage: [TAG=v2] ~/fbody_3dgs/run_3dgs_pbr.sh <id> [extra generate_3dgs_pbr.py args, e.g. --gs-iters 30000]
#   TAG: re-model without touching earlier results -- everything goes to <id>_<TAG> (pbr_grandma/<id>_<TAG>/,
#        MatSpray data/output grandma_<id>_<TAG>, D:\...\grandma_<id>_<TAG>_pbr_sh.ply)
#   other captures: SRC=<jpg dir> GSNAME=<run_3dgs.sh NAME> PNAME=<output name> run_3dgs_pbr.sh <id>
# 2026-12-17: MASKS_UNDIST=<dir> (carve masks, default gs_grandma/<id>/masks_undist), MASKS_PHOTO=<dir> (photo-space
#   person masks, e.g. GVM; skips rembg), RGBA_ARGS (extra make_rgba_input.py options, e.g. --matte_only);
#   after MatSpray: tools/pbr_render_eval.py -> <run>/render_eval_eval.json (PSNR + sharpness vs photo)
# CARVE_ARGS (2026-12-16): extra carve_gs.py options, e.g. "--ratio 0.3 --strict_ratio 0.7" (keeps arms that rembg drops)
set -eo pipefail
ID=${1:?usage: run_3dgs_pbr.sh <capture id> [generate_3dgs_pbr.py args]}
shift
G=$HOME/fbody_3dgs/gs_grandma          # run_3dgs.sh results (read only)
P=$HOME/fbody_3dgs/pbr_grandma
SRC=${SRC:-/mnt/d/fbody_3dgs/data_grandma/grandma/$ID/Data/jpg}
GSNAME=${GSNAME:-grandma_$ID}             # run_3dgs.sh output name
OUT=$ID${TAG:+_$TAG}                     # output id (= ID unless TAG is set)
RUN=$P/${OUT}_run
NAME=${PNAME:-grandma_$OUT}
WIN=/mnt/d/fbody_3dgs/results_$ID
MU=${MASKS_UNDIST:-$G/$ID/masks_undist}
MP=${MASKS_PHOTO:-$P/$OUT/masks_photo}
for f in "$G/$ID/sparse/0" "$MU" "$G/result/${GSNAME}_scene.ply" "$SRC"; do
    [ -e "$f" ] || { echo "missing $f -- run ~/fbody_3dgs/run_3dgs.sh $ID first"; exit 1; }
done
mkdir -p "$RUN"
T="$RUN/timings.txt"; : > "$T"
stage() { local s=$(date +%s.%N); "${@:2}"; echo "$1 $(echo "$(date +%s.%N) - $s" | bc)" >> "$T"; }

# ---- 1. person-only RGBA photos (1/2 resolution) ----
DIST=$(ls -S "$G/$ID"/distorted/sparse/*/images.bin | head -1 | xargs dirname)   # largest COLMAP model
prep() {
    [ -n "$MASKS_PHOTO" ] || ~/venv_rembg/bin/python $G/make_masks.py "$SRC" "$P/$OUT/masks_photo" > "$RUN/masks.log" 2>&1
    ~/miniconda3/envs/fastgs/bin/python $G/carve_gs.py --scene "$G/$ID" --ply "$G/result/${GSNAME}_scene.ply" \
        --masks "$MU" --out "$P/$OUT/person_colmapframe.ply" --keep_frame $CARVE_ARGS > "$RUN/carve.log" 2>&1
    ~/miniconda3/envs/fastgs/bin/python $P/make_rgba_input.py --photos "$SRC" --colmap "$DIST" \
        --person "$P/$OUT/person_colmapframe.ply" --rembg "$MP" $RGBA_ARGS --out "$P/${OUT}_input" --preview "$RUN/rgba_preview.jpg" > "$RUN/rgba.log" 2>&1
}
stage rgba_input prep

# ---- 2. MatSpray (COLMAP -> DiffusionRenderer -> 3DGS -> Spray + Neural Merger -> relight -> PLY) ----
matspray() {
    cd ~/MatSpray
    python3 generate_3dgs_pbr.py --no-gui --input "$P/${OUT}_input" --output "$P/$OUT" --name $NAME \
        --model-type hybrid --mask bgcolor --scale 1.0 --fit pad "$@" > "$RUN/matspray.log" 2>&1
}
stage matspray matspray "$@"

# ---- 3. evaluation (3DGS geometry PSNR inside the mask) + summary for the slide deck ----
CK=$(ls -v ~/MatSpray/output/$NAME/3dgs/chkpnt*.pth | tail -1)
(cd ~/MatSpray && venv/bin/python data/myobj/eval_render.py data/$NAME/base "$CK" > "$RUN/eval.log" 2>&1)
cp "$(dirname "$CK")/eval_render/summary.txt" "$RUN/eval_summary.txt"
~/miniconda3/envs/mia/bin/python $P/summarize_pbr_run.py --id $OUT --run "$RUN" --name $NAME
~/miniconda3/envs/fastgs/bin/python $P/tools/pbr_render_eval.py --ply "$P/$OUT/point_cloud_pbr_sh.ply" \
    --base ~/MatSpray/data/$NAME/base --out "$RUN/render_eval" --save 1 20 40 > "$RUN/render_eval.log" 2>&1 || echo "render_eval failed"

# ---- 4. copy the PBR model for Windows ----
mkdir -p "$WIN"
cp "$P/$OUT/point_cloud_pbr_sh.ply" "$WIN/${NAME}_pbr_sh.ply"
echo "done: $WIN/${NAME}_pbr_sh.ply"
