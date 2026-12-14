"""Step 2: run Make-It-Animatable on the prepared 3DGS and keep the per-Gaussian states it computes.

~/miniconda3/envs/mia/bin/python mia_export.py <pbr_input.ply> <animation .fbx>
Output (MIA writes beside the input): <dir>/pbr_input/pbr_input.blend (armature + animation + skinned Gaussians)
and <dir>/mia_state.npz: gs_in (as loaded), gs_norm (after MIA normalisation), gs_rest (reset to T-pose),
bw (N x bones), all with MIA's 14 columns xyz | opacity | scale(3) | rot wxyz(4) | rgb(3), same order as the input.
"""
import os
import sys

import numpy as np

MIA = os.path.expanduser("~/fbody_3dgs/Make-It-Animatable")
sys.path.insert(0, MIA)
inp, anim = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
os.chdir(MIA)
import app  # noqa: E402

app.init_models()
from gradio.context import LocalContext  # noqa: E402

LocalContext.blocks.set(None)
LocalContext.event_id.set(None)
for name in ("state", "output_joints_coarse", "output_normed_input", "output_sample", "output_joints",
             "output_bw", "output_rest_vis", "output_rest_lbs", "output_anim_vis", "output_anim"):
    if not hasattr(app, name):
        setattr(app, name, type(name, (), {})())

from util.utils import load_gs  # noqa: E402

gs_in = load_gs(inp).numpy()
tonp = lambda t: t.detach().cpu().numpy() if hasattr(t, "detach") else np.asarray(t)  # noqa: E731
saved = False
# bpy may segfault while the pipeline shuts down, so save as soon as the T-pose state exists (before Blender runs)
for out in app._pipeline(inp, is_gs=True, opacity_threshold=0.01, no_fingers=True, rest_pose_type="No",
                         ignore_pose_parts=[], input_normal=False, bw_fix=True, bw_vis_bone="LeftArm",
                         reset_to_rest=True, animation_file=anim, retarget=True, inplace=True):
    db = out.get(app.state) if isinstance(out, dict) else None
    if not saved and db is not None and getattr(db, "gs_rest", None) is not None and db.bw is not None:
        np.savez(os.path.join(os.path.dirname(inp), "mia_state.npz"), gs_in=gs_in, gs_norm=tonp(db.gs),
                 gs_rest=tonp(db.gs_rest), bw=tonp(db.bw).astype(np.float32), anim_path=db.anim_path)
        print("saved mia_state.npz;", db.anim_path, flush=True)
        saved = True
print("pipeline finished", flush=True)
