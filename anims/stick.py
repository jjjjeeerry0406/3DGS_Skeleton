"""Stick-figure contact sheet of Mixamo animations: python stick.py <anim dir> <out.png> <file1> <file2> ..."""
import os
import sys

import bpy
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

args = sys.argv[sys.argv.index("--") + 1:]
src, out, files = args[0], args[1], args[2:]
NF = int(os.environ.get("NF", 8))
fig, axes = plt.subplots(len(files), NF, figsize=(NF * 1.4, len(files) * 1.9))
for r, f in enumerate(files):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=os.path.join(src, f), automatic_bone_orientation=False)
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    a = arm.animation_data.action
    f0, f1 = int(a.frame_range[0]), int(a.frame_range[1])
    for c in range(NF):
        t = int(f0 + (f1 - f0) * c / (NF - 1))
        bpy.context.scene.frame_set(t)
        ax = axes[r, c]
        for pb in arm.pose.bones:
            if pb.parent is None or any(k in pb.name for k in ("Thumb", "Index", "Middle", "Ring", "Pinky", "End", "Toe")):
                continue
            h = arm.matrix_world @ pb.head
            p = arm.matrix_world @ pb.parent.head
            col = "tab:red" if "Left" in pb.name else "tab:blue" if "Right" in pb.name else "k"
            ax.plot([p.x, h.x], [p.z, h.z], color=col, lw=1.5)
        hips = arm.matrix_world @ arm.pose.bones[0].head
        ax.set_xlim(hips.x - 1, hips.x + 1)
        ax.set_ylim(-0.1, 2.0)
        ax.set_aspect("equal")
        ax.axis("off")
        if c == 0:
            ax.set_title(f"{r}: {f[:8]}", fontsize=8, loc="left")
plt.tight_layout()
plt.savefig(out, dpi=70)
print("saved", out)
