"""Full scene with the person replaced: <scene.ply> minus the rows of <person_in_scene.ply> plus <insert.ply>.
usage: compose.py <scene.ply> <person_in_scene.ply> <insert.ply> <out.ply>"""
import sys
import numpy as np
from plyfile import PlyData, PlyElement
scene_p, person_p, ins_p, out_p = sys.argv[1:5]
S = PlyData.read(scene_p).elements[0].data
P = PlyData.read(person_p).elements[0].data
I = PlyData.read(ins_p).elements[0].data
key = lambda d: np.stack([d["x"], d["y"], d["z"]], 1).astype(np.float32).view(np.uint8).reshape(len(d), -1)
ks = {bytes(r): i for i, r in enumerate(key(S))}
hit = [ks.get(bytes(r), -1) for r in key(P)]
missing = sum(h < 0 for h in hit)
keep = np.ones(len(S), bool); keep[[h for h in hit if h >= 0]] = False
names = [n for n in S.dtype.names]
out = np.zeros(int(keep.sum()) + len(I), dtype=[(n, "f4") for n in names])
for n in names:
    out[n][:keep.sum()] = S[n][keep]
    out[n][keep.sum():] = I[n] if n in I.dtype.names else 0.0
PlyData([PlyElement.describe(out, "vertex")]).write(out_p)
print(f"scene {len(S)} - person {len(P)} (unmatched {missing}) + insert {len(I)} -> {len(out)}")
