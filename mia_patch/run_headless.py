"""Headless runner for Make-It-Animatable (no Gradio UI).

Usage:
  python run_headless.py --input /path/to/model.obj [--gs] [--anim "data/Standard Run.fbx"] [--no-anim]
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import app  # noqa: E402


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--input", required=True)
    p.add_argument("--gs", action="store_true", help="input is 3DGS .ply")
    p.add_argument("--opacity_threshold", type=float, default=0.01)
    p.add_argument("--anim", default="data/Standard Run.fbx")
    p.add_argument("--no-anim", action="store_true", help="output static T-pose instead of animation")
    p.add_argument("--rest_pose", default="No", choices=["T-pose", "A-pose", "大-pose", "No"])
    p.add_argument("--normal", action="store_true", help="use normals for blend weights (mesh only)")
    p.add_argument("--no-reset-to-rest", action="store_true")
    args = p.parse_args()

    input_path = os.path.abspath(args.input)
    app.init_models()  # chdir to repo root
    # gradio 6 ContextVars have no default; app._log_message expects None outside a Gradio event.
    from gradio.context import LocalContext
    LocalContext.blocks.set(None)
    LocalContext.event_id.set(None)
    # Pipeline steps return {gradio_component: value}; those globals only exist after init_blocks().
    # Headless: give each a unique placeholder so the dict keys are valid.
    for name in ("state", "output_joints_coarse", "output_normed_input", "output_sample", "output_joints",
                 "output_bw", "output_rest_vis", "output_rest_lbs", "output_anim_vis", "output_anim"):
        if not hasattr(app, name):
            setattr(app, name, type(name, (), {})())
    anim = None if args.no_anim else os.path.abspath(args.anim)

    for _ in app._pipeline(
        input_path,
        is_gs=args.gs,
        opacity_threshold=args.opacity_threshold,
        no_fingers=True,
        rest_pose_type=args.rest_pose,
        ignore_pose_parts=[],
        input_normal=args.normal,
        bw_fix=True,
        bw_vis_bone="LeftArm",
        reset_to_rest=not args.no_reset_to_rest,
        animation_file=anim,
        retarget=True,
        inplace=True,
    ):
        pass


if __name__ == "__main__":
    main()
