"""Scan Mixamo animation FBX files (names are hashes) and compute motion features with bpy.

python scan_anims.py <anim dir> <out csv> [start] [count]
Features per file: frames, hip horizontal net displacement / path length / range (cm), hip vertical std,
arm / leg / spine rotation activity (mean angular change per frame, deg).
"""
import csv
import math
import os
import sys

import bpy

src, out = sys.argv[1], sys.argv[2]
start = int(sys.argv[3]) if len(sys.argv) > 3 else 0
count = int(sys.argv[4]) if len(sys.argv) > 4 else 10 ** 9
files = sorted(f for f in os.listdir(src) if f.endswith(".fbx"))[start:start + count]
GROUPS = {"arm": ["LeftArm", "RightArm", "LeftForeArm", "RightForeArm"],
          "leg": ["LeftUpLeg", "RightUpLeg", "LeftLeg", "RightLeg"],
          "spine": ["Spine", "Spine1", "Spine2", "Neck", "Head"]}

rows = []
for i, f in enumerate(files):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    try:
        bpy.ops.import_scene.fbx(filepath=os.path.join(src, f), automatic_bone_orientation=False)
    except Exception as e:  # noqa: BLE001
        print("fail", f, e, flush=True)
        continue
    arm = next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
    act = arm.animation_data.action if arm and arm.animation_data else None
    if act is None:
        continue
    fr = act.frame_range
    frames = list(range(int(fr[0]), int(fr[1]) + 1))
    if len(frames) < 10:
        continue

    def pb(name):
        for p in arm.pose.bones:
            if p.name.endswith(name) and (p.name == name or p.name.endswith(":" + name)):
                return p
        return None

    hips = pb("Hips")
    pos, rots = [], {g: [] for g in GROUPS}
    scene = bpy.context.scene
    step = max(1, len(frames) // 150)
    for t in frames[::step]:
        scene.frame_set(t)
        hw = arm.matrix_world @ hips.head if hips else None
        pos.append((hw.x, hw.y, hw.z) if hw else (0, 0, 0))
        for g, names in GROUPS.items():
            qs = []
            for n in names:
                b = pb(n)
                if b:
                    qs.append(b.matrix.to_quaternion())
            rots[g].append(qs)
    # hip motion (scene units; Mixamo FBX imports in metres * 0.01 scale -> use as-is, compare relatively)
    xs = [p[0] for p in pos]; ys = [p[1] for p in pos]; zs = [p[2] for p in pos]
    net = math.dist((xs[0], ys[0]), (xs[-1], ys[-1]))
    path = sum(math.dist((xs[k], ys[k]), (xs[k + 1], ys[k + 1])) for k in range(len(xs) - 1))
    rng = max(max(xs) - min(xs), max(ys) - min(ys))
    zm = sum(zs) / len(zs); zstd = (sum((z - zm) ** 2 for z in zs) / len(zs)) ** 0.5
    height = max(zs) if zs else 1
    act_deg = {}
    for g, seq in rots.items():
        tot, n = 0.0, 0
        for a, b in zip(seq, seq[1:]):
            for qa, qb in zip(a, b):
                tot += math.degrees(qa.rotation_difference(qb).angle); n += 1
        act_deg[g] = tot / max(n, 1) / step
    rows.append(dict(file=f, frames=len(frames), fps=scene.render.fps, net=net, path=path, range=rng,
                     zstd=zstd, hip_h=zm, arm=act_deg["arm"], leg=act_deg["leg"], spine=act_deg["spine"]))
    if i % 50 == 0:
        print(i, f, rows[-1], flush=True)

with open(out, "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
    w.writeheader(); w.writerows(rows)
print("done", len(rows))
