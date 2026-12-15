"""Add more Mixamo animations to an MIA rig .blend, retargeted the same way MIA does (Auto-Rig Pro, in place).

Run with the MIA python (bpy 4.x) from the Make-It-Animatable folder:
  python add_anims.py <in.blend> <out.blend> <anim1.fbx> [anim2.fbx ...]
Each action is named after the FBX file stem and kept with a fake user, so gs_blend_export.py
(Unreal .blend import) re-keys and exports every one of them as its own animation.
The input .blend is not modified.
"""
import os
import sys

import bpy

sys.path.insert(0, os.getcwd())
from util import blender_utils  # noqa: E402

src, dst, anims = sys.argv[1], sys.argv[2], sys.argv[3:]
assert os.path.abspath(src) != os.path.abspath(dst), "refuse to overwrite the input .blend"
bpy.ops.wm.open_mainfile(filepath=src)
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
orig = arm.animation_data.action if arm.animation_data else None
for a in bpy.data.actions:
    a.use_fake_user = True
print("rig", arm.name, "existing actions", [a.name for a in bpy.data.actions])

for path in anims:
    name = os.path.splitext(os.path.basename(path))[0]
    before_objs = set(bpy.data.objects)
    before_acts = set(bpy.data.actions)
    bpy.ops.import_scene.fbx(filepath=os.path.abspath(path))
    new_objs = [o for o in bpy.data.objects if o not in before_objs]
    src_arm = next(o for o in new_objs if o.type == "ARMATURE")
    src_act = src_arm.animation_data.action
    blender_utils.set_action(arm, src_act)
    blender_utils.retarget(src_arm, arm, inplace=True)
    act = arm.animation_data.action
    assert act is not None and act is not src_act, f"retarget produced no action for {name}"
    act.name = name
    act.use_fake_user = True
    f0, f1 = act.frame_range
    for a in list(bpy.data.actions):
        if a not in before_acts and a is not act:
            bpy.data.actions.remove(a, do_unlink=True)
    for o in new_objs:
        bpy.data.objects.remove(o, do_unlink=True)
    print(f"added {name}: frames {int(f0)}-{int(f1)}")

if orig is not None:
    blender_utils.set_action(arm, orig)
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(dst))
print("actions", [a.name for a in bpy.data.actions])
print("saved", dst)
