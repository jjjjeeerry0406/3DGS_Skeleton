"""MIA joints.glb -> <out>.npy (joint centers, normalized space) + <out>_names.txt, for skel_overlay.py."""
import json, struct, sys
import numpy as np
b = open(sys.argv[1], "rb").read()
jl = struct.unpack_from("<I", b, 12)[0]
J = json.loads(b[20:20 + jl])
names, cs = [], []
for node in J["nodes"]:
    if "mesh" not in node:
        continue
    nm = node.get("name", "")
    if ":" in nm or nm.startswith("mixamo"):
        a = J["accessors"][J["meshes"][node["mesh"]]["primitives"][0]["attributes"]["POSITION"]]
        names.append(nm); cs.append((np.array(a["min"]) + np.array(a["max"])) / 2)
np.save(sys.argv[2] + ".npy", np.array(cs))
open(sys.argv[2] + "_names.txt", "w").write("\n".join(names))
print(len(names), "joints")
