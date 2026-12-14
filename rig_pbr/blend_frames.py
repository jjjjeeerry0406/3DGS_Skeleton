"""Step 3: read the animated rig from MIA's .blend (bone deform matrices per frame + per-Gaussian weights).

~/miniconda3/envs/mia/bin/python blend_frames.py <pbr_input.blend> <out .npz>
The 'mesh' object holds one vertex per Gaussian (T-pose, same order as the input) skinned by the armature.
Saves rest (N,3 world), W (N,B normalised weights), D (F,B,4,4 world-space deform of each bone per frame),
frames, fps, and checks the result against Blender's own deformed mesh.
"""
import sys

import bpy
import numpy as np

blend, out = sys.argv[-2], sys.argv[-1]
bpy.ops.wm.open_mainfile(filepath=blend)
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
mesh = next(o for o in bpy.data.objects if o.type == "MESH" and o.name == "mesh")
n = len(mesh.data.vertices)
co = np.empty(n * 3, np.float32)
mesh.data.vertices.foreach_get("co", co)
Mw = np.array(mesh.matrix_world)
rest = co.reshape(-1, 3) @ Mw[:3, :3].T + Mw[:3, 3]

bones = [pb.name for pb in arm.pose.bones]
gidx = {g.index: bones.index(g.name) for g in mesh.vertex_groups if g.name in bones}
W = np.zeros((n, len(bones)), np.float32)
for v in mesh.data.vertices:
    for g in v.groups:
        if g.group in gidx:
            W[v.index, gidx[g.group]] = g.weight
s = W.sum(1, keepdims=True)
print(f"{n} vertices, {len(bones)} bones, unweighted {(s[:, 0] == 0).sum()}")
W = np.where(s > 0, W / np.where(s > 0, s, 1), 0)

act = arm.animation_data.action
f0, f1 = int(act.frame_range[0]), int(act.frame_range[1])
frames = list(range(f0, f1 + 1))
Aw = np.array(arm.matrix_world)
Aw_inv = np.linalg.inv(Aw)
D = np.zeros((len(frames), len(bones), 4, 4), np.float32)
scene = bpy.context.scene
check = []
for k, f in enumerate(frames):
    scene.frame_set(f)
    for b, pb in enumerate(arm.pose.bones):
        D[k, b] = Aw @ np.array(pb.matrix) @ np.linalg.inv(np.array(pb.bone.matrix_local)) @ Aw_inv
    if k in (0, len(frames) // 2):
        dg = bpy.context.evaluated_depsgraph_get()
        ev = mesh.evaluated_get(dg)
        m = ev.to_mesh()
        dc = np.empty(n * 3, np.float32)
        m.vertices.foreach_get("co", dc)
        ev.to_mesh_clear()
        blender = dc.reshape(-1, 3) @ Mw[:3, :3].T + Mw[:3, 3]
        M = np.einsum("nb,bij->nij", W, D[k])
        mine = np.einsum("nij,nj->ni", M[:, :3, :3], rest) + M[:, :3, 3]
        err = np.linalg.norm(mine - blender, axis=1)
        size = np.ptp(rest, 0).max()
        check.append((f, float(np.median(err) / size), float(np.percentile(err, 99) / size)))
        print(f"frame {f}: my skinning vs Blender, median {check[-1][1]:.2e}, p99 {check[-1][2]:.2e} of model size")
np.savez(out, rest=rest, W=W, D=D, frames=np.array(frames), fps=scene.render.fps, bones=np.array(bones),
         check=np.array(check))
print(f"saved {out}: {len(frames)} frames @ {scene.render.fps} fps")
