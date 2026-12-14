"""Render a 3D file (glb/fbx/obj) with Blender Cycles from fixed views (for the report).

python render_bpy.py --input X.glb --out prefix [--frames 1 8 16] [--views front side] [--size 900]
Writes <prefix>_<view>[_f<frame>].png. Meshes with only vertex colors get a color-attribute material.
"""
import argparse
import math

import bpy
from mathutils import Vector

p = argparse.ArgumentParser()
p.add_argument("--input", required=True)
p.add_argument("--out", required=True)
p.add_argument("--frames", type=int, nargs="*", default=[])
p.add_argument("--views", nargs="*", default=["front", "side"])
p.add_argument("--size", type=int, default=900)
p.add_argument("--hide", nargs="*", default=[], help="hide objects whose name contains any of these")
args = p.parse_args()

bpy.ops.wm.read_factory_settings(use_empty=True)
ext = args.input.lower().rsplit(".", 1)[-1]
if ext in ("glb", "gltf"):
    bpy.ops.import_scene.gltf(filepath=args.input)
elif ext == "fbx":
    bpy.ops.import_scene.fbx(filepath=args.input)
elif ext == "obj":
    bpy.ops.wm.obj_import(filepath=args.input, forward_axis="NEGATIVE_Z", up_axis="Y")

scene = bpy.context.scene
for o in scene.objects:
    if any(h in o.name for h in args.hide):
        o.hide_render = True
    if o.type != "MESH":
        continue
    me = o.data
    has_tex = any(
        n.type == "TEX_IMAGE" for m in me.materials if m and m.use_nodes for n in m.node_tree.nodes
    )
    if not has_tex and len(me.color_attributes):
        mat = bpy.data.materials.new("vcol")
        mat.use_nodes = True
        nt = mat.node_tree
        attr = nt.nodes.new("ShaderNodeVertexColor")
        attr.layer_name = me.color_attributes[0].name
        nt.links.new(attr.outputs["Color"], nt.nodes["Principled BSDF"].inputs["Base Color"])
        me.materials.clear()
        me.materials.append(mat)

# render settings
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
scene.cycles.samples = 48
scene.cycles.use_denoising = False
scene.render.resolution_x = scene.render.resolution_y = args.size
scene.render.film_transparent = False
scene.view_settings.view_transform = "Standard"
world = bpy.data.worlds.new("w")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (1, 1, 1, 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.9
scene.world = world
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy = 2.5
sun.rotation_euler = (math.radians(50), 0, math.radians(30))
scene.collection.objects.link(sun)

cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
cam.data.type = "ORTHO"
scene.collection.objects.link(cam)
scene.camera = cam


def bbox():
    dg = bpy.context.evaluated_depsgraph_get()
    lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
    for o in scene.objects:
        if o.type != "MESH" or o.hide_render:
            continue
        oe = o.evaluated_get(dg)
        me = oe.to_mesh()
        mw = oe.matrix_world
        for v in me.vertices:
            w = mw @ v.co
            lo = Vector(map(min, lo, w))
            hi = Vector(map(max, hi, w))
        oe.to_mesh_clear()
    return lo, hi


VIEWS = {"front": Vector((0, -1, 0)), "side": Vector((1, 0, 0)), "back": Vector((0, 1, 0)),
         "three4": Vector((0.7, -0.7, 0))}
frames = args.frames or [None]
for f in frames:
    if f is not None:
        scene.frame_set(f)
    lo, hi = bbox()
    c, ext3 = (lo + hi) / 2, hi - lo
    for v in args.views:
        d = VIEWS[v].normalized()
        cam.location = c - d * (ext3.length * 2)
        cam.rotation_euler = (-d).to_track_quat("Z", "Y").to_euler() if False else d.to_track_quat("-Z", "Y").to_euler()
        cam.data.ortho_scale = max(ext3.z, ext3.x, ext3.y) * 1.08
        cam.data.clip_end = ext3.length * 10
        scene.render.filepath = f"{args.out}_{v}" + (f"_f{f:03d}" if f is not None else "") + ".png"
        bpy.ops.render.render(write_still=True)
        print("wrote", scene.render.filepath)
