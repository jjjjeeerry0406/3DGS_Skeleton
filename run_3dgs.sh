#!/usr/bin/env bash
# [3DGS] Photos -> person 3DGS (FastGS) for one grandma capture. Standalone: no rigging, no PBR.
# Output: gs_grandma/result/grandma_<id>_gs.ply (person, upright, 1.38 m) + grandma_<id>_scene.ply (full scene),
#         gs_grandma/<id>_run/summary.json (modeling time + PSNR) and orbit_az*.png for the slide-deck record;
#         the two .ply files are copied to D:\fbody_3dgs\results_<id>\
# Usage: ~/fbody_3dgs/run_3dgs.sh <id>      e.g. run_3dgs.sh 21286
#        other captures: SRC=<jpg dir> NAME=<output name> RING_M=1.17 run_3dgs.sh <id>
#        (RING_M: metric camera-ring radius; grandma 21285/21314 at 1.38 m give 1.18 / 1.16 m)
# CARVE_ARGS (2026-12-16): extra carve_gs.py options, e.g. "--ratio 0.3 --strict_ratio 0.7" (keeps arms that rembg drops)
set -eo pipefail
ID=${1:?usage: run_3dgs.sh <capture id>}
G=$HOME/fbody_3dgs/gs_grandma
SRC=${SRC:-/mnt/d/fbody_3dgs/data_grandma/grandma/$ID/Data/jpg}
NAME=${NAME:-grandma_$ID}
DATA=$G/$ID                  # COLMAP scene (input/, images/, sparse/0, masks_undist/)
RUN=$G/${ID}_run             # logs + timings of this run
OUT=$G/output_fastgs_$ID
WIN=/mnt/d/fbody_3dgs/results_$ID
[ -d "$SRC" ] || { echo "no photos: $SRC"; exit 1; }
source ~/miniconda3/etc/profile.d/conda.sh
rm -rf "$RUN" && mkdir -p "$RUN" "$G/result"
T="$RUN/timings.txt"
stage() { local s=$(date +%s.%N); "${@:2}"; echo "$1 $(echo "$(date +%s.%N) - $s" | bc)" >> "$T"; }

# ---- 1. photos -> local disk ----
copy() { rm -rf "$DATA" && mkdir -p "$DATA/input" "$DATA/distorted/sparse" && cp "$SRC"/*.jpg "$DATA/input/"; }
stage copy copy

# ---- 2. COLMAP poses (settings from ~/gs_all_test/run_fastpgsr.sh) ----
colmap_run() {
    conda activate colmap
    colmap feature_extractor --database_path $DATA/distorted/database.db --image_path $DATA/input \
        --ImageReader.single_camera 0 --ImageReader.camera_model OPENCV --FeatureExtraction.use_gpu 1 \
        --SiftExtraction.peak_threshold 0.002 --SiftExtraction.domain_size_pooling 1 \
        --SiftExtraction.estimate_affine_shape 0 --SiftExtraction.max_num_features 16384
    colmap exhaustive_matcher --database_path $DATA/distorted/database.db --FeatureMatching.use_gpu 1 \
        --FeatureMatching.guided_matching 1
    colmap mapper --database_path $DATA/distorted/database.db --image_path $DATA/input \
        --output_path $DATA/distorted/sparse --Mapper.ba_global_function_tolerance=0.000001 \
        --Mapper.init_min_num_inliers 50 --Mapper.abs_pose_min_num_inliers 15
    BEST=$(for d in $DATA/distorted/sparse/*; do
        echo "$(colmap model_analyzer --path $d 2>&1 | grep -oP 'Registered images: \K[0-9]+') $d"
    done | sort -n | tail -1 | cut -d' ' -f2)
    colmap image_undistorter --image_path $DATA/input --input_path $BEST --output_path $DATA --output_type COLMAP
    mkdir -p $DATA/sparse/0 && find $DATA/sparse -maxdepth 1 -type f -exec mv {} $DATA/sparse/0/ \;
    colmap model_analyzer --path $DATA/sparse/0 > "$RUN/colmap_stats.txt" 2>&1
    conda deactivate
}
stage colmap colmap_run > "$RUN/colmap.log" 2>&1
grep -E "Registered|Points|reprojection" "$RUN/colmap_stats.txt"

# ---- 3. person masks (background, CPU) + FastGS training (GPU) ----
~/venv_rembg/bin/python $G/make_masks.py $DATA/images $DATA/masks_undist > "$RUN/masks.log" 2>&1 &
MPID=$!
train_run() {
    conda activate fastgs
    cd ~/gs_all_test/FastGS && rm -rf "$OUT"
    python train.py -s $DATA -m $OUT -r 2 --densification_interval 500 --optimizer_type default \
        --highfeature_lr 0.02 --grad_abs_thresh 0.0008 --mult 0.7 --test_iterations -1 > "$RUN/train.log" 2>&1
    conda deactivate
}
stage train train_run
stage masks_wait wait $MPID

# ---- 4. carve the person, make upright, 1.38 m ----
PLY=$OUT/point_cloud/iteration_30000/point_cloud.ply
cp $PLY $G/result/${NAME}_scene.ply
stage carve ~/miniconda3/envs/fastgs/bin/python $G/carve_gs.py --scene $DATA --ply $PLY \
    --masks $DATA/masks_undist --out $G/result/${NAME}_gs.ply ${RING_M:+--ring_m $RING_M} $CARVE_ARGS > "$RUN/carve.log" 2>&1
cat "$RUN/carve.log"

# ---- 5. PSNR (training views, training resolution) + run summary + turntable renders ----
~/miniconda3/envs/fastgs/bin/python $G/render_gs.py --ply $PLY --scene $DATA --psnr --downscale 2 \
    --masks $DATA/masks_undist --out "$RUN/psnr" > "$RUN/psnr.log" 2>&1
cat "$RUN/psnr.log" | grep PSNR
~/miniconda3/envs/mia/bin/python $G/summarize_run.py --id $ID --work "$RUN"
~/miniconda3/envs/fastgs/bin/python $G/render_gs.py --ply $G/result/${NAME}_gs.ply --orbit --out "$RUN/orbit" > /dev/null 2>&1

# ---- 6. copies for Windows ----
mkdir -p "$WIN"
cp $G/result/${NAME}_gs.ply $G/result/${NAME}_scene.ply "$WIN/"
echo "done: $WIN"
