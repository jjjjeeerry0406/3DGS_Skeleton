"""Render a rigged + animated mesh (.fbx from Make-It-Animatable) to an mp4 with Blender Cycles.

~/miniconda3/envs/mia/bin/python render_anim_bpy.py --input X.fbx --out dir [--view back] [--step 2] [--size 540]
The camera is fixed for the whole clip (framed on the union bounding box of all frames) so the motion is visible.
View names as in render_bpy.py; for the MIA outputs "back" (+Y looking at -Y) shows the face.
Writes <out>/frames/NNNN.png, <out>/anim.mp4 (30 fps) and <out>/sheet.jpg (6 evenly spaced frames).
"""
import argparse
import math
import os
import subprocess

import bpy
from mathutils import Vector

p = argparse.ArgumentParser()
p.add_argument("--input", required=True)
p.add_argument("--out", required=True)
p.add_argument("--view", default="back")
p.add_argument("--step", type=int, default=1, help="render every n-th animation frame")
p.add_argument("--size", type=int, default=540)
p.add_argument("--samples", type=int, default=32)
p.add_argument("--ffmpeg", default=os.path.expanduser("~/miniconda3/envs/lyra2/bin/ffmpeg"))
args = p.parse_args()
os.makedirs(f"{args.out}/frames", exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=args.input)
scene = bpy.context.scene
arm = next(o for o in scene.objects if o.type == "ARMATURE")
act = arm.animation_data.action if arm.animation_data else None
f0, f1 = (int(act.frame_range[0]), int(act.frame_range[1])) if act else (1, 1)
src_fps = scene.render.fps / scene.render.fps_base
print(f"action {act.name if act else None}: frames {f0}-{f1} @ {src_fps:g} fps")

scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
for dev_type in ("OPTIX", "CUDA"):
    try:
        prefs.compute_device_type = dev_type
        prefs.get_devices()
        if any(d.type == dev_type for d in prefs.devices):
            for d in prefs.devices:
                d.use = d.type == dev_type
            scene.cycles.device = "GPU"
            break
    except TypeError:
        continue
scene.cycles.samples = args.samples
scene.cycles.use_denoising = False
scene.render.resolution_x = scene.render.resolution_y = args.size
scene.view_settings.view_transform = "Standard"
world = bpy.data.worlds.new("w")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (1, 1, 1, 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.9
scene.world = world
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy = 2.5
sun.rotation_euler = (math.radians(50), 0, math.radians(200))
scene.collection.objects.link(sun)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
cam.data.type = "ORTHO"
scene.collection.objects.link(cam)
scene.camera = cam


def bbox():
    dg = bpy.context.evaluated_depsgraph_get()
    lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
    for o in scene.objects:
        if o.type != "MESH":
            continue
        oe = o.evaluated_get(dg)
        me = oe.to_mesh()
        mw = oe.matrix_world
        for v in list(me.vertices)[::7]:
            w = mw @ v.co
            lo = Vector(map(min, lo, w))
            hi = Vector(map(max, hi, w))
        oe.to_mesh_clear()
    return lo, hi


lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
for f in range(f0, f1 + 1, max(1, (f1 - f0) // 24)):
    scene.frame_set(f)
    a, b = bbox()
    lo, hi = Vector(map(min, lo, a)), Vector(map(max, hi, b))
VIEWS = {"front": Vector((0, -1, 0)), "side": Vector((1, 0, 0)), "back": Vector((0, 1, 0)),
         "three4": Vector((0.7, 0.7, 0))}
d = VIEWS[args.view].normalized()
c, ext3 = (lo + hi) / 2, hi - lo
cam.location = c - d * (ext3.length * 2)
cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
cam.data.ortho_scale = max(ext3.z, ext3.x, ext3.y) * 1.05
cam.data.clip_end = ext3.length * 10

rendered = []
for i, f in enumerate(range(f0, f1 + 1, args.step)):
    scene.frame_set(f)
    scene.render.filepath = f"{args.out}/frames/{i:04d}.png"
    bpy.ops.render.render(write_still=True)
    rendered.append(scene.render.filepath)
    print(f"frame {f} -> {scene.render.filepath}", flush=True)

fps = src_fps / args.step
subprocess.run([args.ffmpeg, "-y", "-loglevel", "error", "-framerate", f"{fps:g}", "-i", f"{args.out}/frames/%04d.png",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", f"{args.out}/anim.mp4"], check=True)
idx = [round(k * (len(rendered) - 1) / 5) for k in range(6)]
subprocess.run([args.ffmpeg, "-y", "-loglevel", "error"] + sum([["-i", rendered[k]] for k in idx], [])
               + ["-filter_complex", "".join(f"[{k}]" for k in range(6)) + "hstack=inputs=6", f"{args.out}/sheet.jpg"],
               check=True)
print(f"done: {len(rendered)} frames, {fps:g} fps -> {args.out}/anim.mp4")
